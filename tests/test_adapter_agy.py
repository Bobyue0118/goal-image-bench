"""Set SIMPLE_RUA_CLI_FIXTURES=1 to exercise agy 1.6.1 or 1.6.5 with an offline Gemini server."""

import json
import os
import sqlite3
import subprocess
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from simple_rua.agents import HARNESSES, Opening
from simple_rua.agents.adapter import AllOf, InferenceEnd, ToolResult
from simple_rua.agents.evaluation import Evaluation
from simple_rua.agents.gemini import check_model, completion
from simple_rua.recording.decisions import MissingEvidence
from simple_rua.recording.requests import summarize
from simple_rua.recording.stream import StreamDecisions
from simple_rua.runner import collect
from simple_rua.tools.bridge import Bridge

MODEL = "gemini-4-neon-high"
TOOL = "mcp_robot_get_robot_spec"
BODY = dict(contents=[dict(role="user", parts=[dict(text="check")])])


def response(*ids, stop="STOP", image=False):
    parts = []
    for key in ids:
        fn = dict(name=TOOL, args={"toolSummary": "Check robot"})
        if key is not None:
            fn["id"] = key
        parts.append(dict(functionCall=fn))
    if image:
        parts.append(
            dict(
                functionCall=dict(
                    id="provider-image",
                    name="mcp_robot_view_image",
                    args={"path": "../obs/start.png", "toolSummary": "View"},
                )
            )
        )
    candidate = dict(
        content=dict(role="model", parts=parts or [dict(text="Done.")]), index=0, finishReason=stop
    )
    msg = dict(
        candidates=[candidate],
        responseId="tools" if parts else "answer",
        modelVersion="gemini-4-neon",
        usageMetadata=dict(
            promptTokenCount=20,
            candidatesTokenCount=7,
            thoughtsTokenCount=11,
            cachedContentTokenCount=3,
            totalTokenCount=38,
        ),
    )
    return b"data: " + json.dumps(msg).encode() + b"\n\n"


class AntigravityAdapter(unittest.TestCase):
    def setUp(self):
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.stack = self.enterContext(ExitStack())
        for name in ("work", "trace", "obs"):
            (self.out / name).mkdir()
        self.opening = Opening(
            "Inspect twice",
            {},
            ("get_robot_spec", "view_image"),
            {"image_path": "../obs/start.png"},
            (dict(label="target", index=1, image_path="../obs/goal.png"),),
        )
        self.agent = HARNESSES["agy"](self.out, MODEL, None, stack=self.stack)
        self.ev = Evaluation(self.agent, adapter_v1=True)
        self.ev.tools = self.opening.tools

    def prepare(self):
        with patch.object(self.agent, "version", return_value="1.6.1"):
            self.agent.prepare_adapter(False)

    def emit(self, *ids):
        self.prepare()
        self.agent.provider_start("r", 1, BODY)
        data = response(*ids)
        for i in range(0, len(data), 7):
            self.agent.provider_chunk("r", 3, data[i : i + 7])
        self.assertFalse(self.ev.calls)
        self.agent.provider_end("r", 11, 200)

    def hook(self, phase, at, *, broken=False, step=2):
        with self.agent.probe.open("a") as out:
            print(
                json.dumps(
                    dict(
                        session="session",
                        model=MODEL,
                        step=step,
                        call_id="provider-ID",
                        phase=phase,
                        name=TOOL,
                        at_ns=at,
                        decision="allow",
                        transport_error=broken,
                    )
                ),
                file=out,
            )

    def rpc(self, step=2, hook_step=2):
        self.hook("PreToolUse", 14, step=hook_step)
        self.ev.observe_rpc(
            {
                "progressToken": f"channel:{step}",
                "antigravity.google/conversation_id": "session",
                "antigravity.google/root_conversation_id": "session",
            },
            7,
            15,
        )

    def test_batch_identity_and_late_stdout(self):
        self.emit("provider-ID", "other-ID")
        a, b = self.ev.calls["r"].values()
        self.assertEqual(self.ev.ends["r"].calls, ("provider-ID", "other-ID"))
        self.assertEqual((a.at_ns, b.at_ns, a.upper_bound, b.upper_bound), (11, 11, True, True))
        self.assertEqual(self.agent.dispatch_condition(a, ()), InferenceEnd("r"))
        self.assertEqual(
            self.agent.dispatch_condition(b, (a,)), AllOf(InferenceEnd("r"), ToolResult(a.call_id))
        )
        self.assertEqual(
            self.agent.resume_condition(self.ev.ends["r"], (a, b)),
            AllOf(ToolResult(a.call_id), ToolResult(b.call_id)),
        )
        self.rpc()
        original = self.ev.requests()
        # As in Neon call 20, agent_response DONE appears after RPC ingress.
        self.ev.observe(
            dict(
                event="step_update",
                step_update=dict(
                    conversation_id="session",
                    step_index=1,
                    step_type="agent_response",
                    state="DONE",
                    duration_seconds=20.221315872,
                ),
            ),
            100,
        )
        self.assertEqual(self.ev.requests(), original)
        self.assertEqual(self.ev.bindings[7], ("r", "provider-ID", 15))
        self.assertFalse(self.ev.deliveries)
        self.hook("PostToolUse", 71)
        self.ev.refresh()
        self.assertEqual(self.ev.deliveries, {("r", "provider-ID"): 71})

    def test_no_inference_before_results(self):
        self.emit("provider-ID")
        self.rpc()
        with self.assertRaisesRegex(MissingEvidence, "unavailable"):
            self.agent.provider_start("later", 100, BODY)

    def test_no_result_on_disconnection(self):
        self.emit("provider-ID")
        self.rpc()
        self.hook("PostToolUse", 71, broken=True)
        with self.assertRaisesRegex(MissingEvidence, "broken"):
            self.ev.refresh()
        self.assertFalse(self.ev.deliveries)

    def test_truncated_probe(self):
        self.emit()
        self.ev.observe(dict(event="init", conversation_id="session", init=dict(model=MODEL)), 2)
        self.agent.probe.write_bytes(b'{"phase":"PreTool')
        with self.assertRaises(MissingEvidence):
            self.ev.observe(
                dict(
                    event="result",
                    result=dict(status="SUCCESS", conversation_id="session", num_turns=1, response="Done."),
                ),
                20,
            )
        self.assertFalse(self.ev.ends["r"].final)

    def test_receipts_survive_gaps_in_ui_history(self):
        self.emit("provider-ID")
        self.ev.observe(dict(event="init", conversation_id="session", init=dict(model=MODEL)), 2)
        self.rpc(step=17, hook_step=17)
        self.hook("PostToolUse", 71, step=17)
        self.agent.provider_start("next", 72, BODY)
        self.agent.provider_chunk("next", 73, response())
        self.agent.provider_end("next", 74, 200)
        self.ev.observe(
            dict(
                event="result",
                result=dict(status="SUCCESS", conversation_id="session", num_turns=1, response="Done."),
            ),
            75,
        )
        self.assertTrue(self.ev.ends["next"].final)
        self.assertEqual(self.ev.deliveries, {("r", "provider-ID"): 71})

    def test_mismatched_post_hook_cannot_confirm_a_call(self):
        self.emit("provider-ID")
        self.rpc()
        self.hook("PostToolUse", 71, step=3)
        with self.assertRaisesRegex(MissingEvidence, "broken"):
            self.ev.refresh()
        self.assertFalse(self.ev.deliveries)

    def test_unsupported_tool(self):
        self.prepare()
        self.agent.provider_start("r", 1, BODY)
        self.agent.provider_chunk("r", 3, response("id").replace(TOOL.encode(), b"command"))
        with self.assertRaisesRegex(MissingEvidence, "Unsupported Gemini tool"):
            self.agent.provider_end("r", 4, 200)
        self.assertEqual(self.ev.violations, {"command"})
        self.assertFalse(self.ev.calls)

    def test_conflicting_mcp_step(self):
        self.emit("provider-ID")
        with self.assertRaisesRegex(MissingEvidence, "MCP"):
            self.rpc(step=3)
        self.assertFalse(self.ev.bindings)

    def test_login_requires_supported_cli(self):
        with patch.object(self.agent, "version", return_value="1.6.1"):
            with self.assertRaisesRegex(RuntimeError, "AGY_USE_LOGIN"):
                self.agent.prepare_adapter(True)
        self.assertIn("incomplete_telemetry", self.ev.audit()["failures"])

    def test_login_uses_live_planner_step_and_counts_initial_retry(self):
        self.enterContext(patch("simple_rua.agents.agy_v1.calibrate", return_value=(0, -(10**9))))
        with patch.object(self.agent, "version", return_value="1.6.5"):
            self.agent.prepare_adapter(True)
        self.agent.observe_native(dict(event="init", conversation_id="session", init=dict(model=MODEL)))
        self.agent._hook(dict(session="session", model=MODEL, phase="PreInvocation", at_ns=1))
        folder = self.agent.home / ".gemini/antigravity-cli/conversations"
        folder.mkdir(parents=True)
        db = sqlite3.connect(folder / "session.db")
        self.addCleanup(db.close)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE steps(idx, step_type, status, metadata, step_payload)")

        def step(idx, a, b, calls):
            times = b"\x0a\x04\x08\x01\x10" + bytes([a]) + b"\x42\x04\x08\x01\x10" + bytes([b])
            body = b""
            for key, name in calls:
                pair = b"\x0a" + bytes([len(key)]) + key + b"\x12" + bytes([len(name)]) + name
                body += b"\x3a" + bytes([len(pair)]) + pair
            db.execute(
                "INSERT INTO steps VALUES(?,15,3,?,?)", (idx, times, b"\xa2\x01" + bytes([len(body)]) + body)
            )
            db.commit()

        db.execute("INSERT INTO steps VALUES(0,17,3,NULL,NULL)")
        step(1, 7, 11, [(b"img", b"read_file"), (b"provider-ID", TOOL.encode())])
        self.rpc(step=3, hook_step=3)
        self.ev.returned[7] = 16
        self.hook("PostToolUse", 17, step=3)
        step(4, 19, 31, [])
        result = dict(status="SUCCESS", conversation_id="session", response="OK", num_turns=1)
        self.agent.observe_native(dict(event="result", result=result))
        first, last = self.ev.requests(final=True)
        self.assertEqual((first.start_ns, first.end_ns, last.start_ns, last.end_ns), (1, 11, 19, 31))
        self.assertEqual(self.ev.ends[first.id].calls, ("provider-ID",))
        self.assertEqual(self.ev.deliveries[first.id, "provider-ID"], 17)
        self.assertEqual(self.ev.bindings[7], (first.id, "provider-ID", 15))
        self.assertFalse(self.ev.audit()["failures"])
        (self.ev.trace / "agent.jsonl").touch()
        saved = list(self.agent.model_requests(self.ev.trace))
        self.assertEqual([x.timing_source for x in saved], ["agy.subscription.steps"] * 2)
        self.assertEqual(saved[0].points, {"planner_start": 7})

    def test_login_rejects_incomplete_step(self):
        from simple_rua.agents.agy_steps import _fields

        for raw in (b"\x80", b"\x0a\x03x", b"\x00"):
            with self.assertRaises(MissingEvidence):
                list(_fields(raw))

    def test_login_requires_matching_local_rejection(self):
        from simple_rua.agents.agy_steps import _rejected

        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE steps(idx, step_type, status, metadata, error_details)")
        meta = b"\x22\x08\x0a\x01a\x12\x03run"
        reason = b'unknown tool: "run"'
        db.execute("INSERT INTO steps VALUES(2,132,4,?,?)", (meta, bytes([18, len(reason)]) + reason))
        self.assertTrue(_rejected(db, 1, "a", "run"))
        self.assertFalse(_rejected(db, 1, "b", "run"))
        self.assertFalse(_rejected(db, 1, "a", "clock"))
        db.execute("INSERT INTO steps VALUES(1,15,3,NULL,NULL)")
        self.assertFalse(_rejected(db, 0, "a", "run"))

    def test_login_can_view_own_png_but_not_links_or_other_files(self):
        from simple_rua.agents.agy_permissions import decide

        def allowed(path):
            tool = dict(name="read_file", args=dict(Path=str(path)))
            return decide(self.agent.home, dict(toolCall=tool, conversationId="session"))

        clip = self.out / "work/goal_zoom.png"
        Image.new("RGB", (16, 16), "blue").save(clip)
        self.assertEqual(allowed(clip), "auto_approve")
        private = self.out / "trace/private.png"
        private.write_bytes(clip.read_bytes())
        self.assertEqual(allowed(private), "deny")
        link = self.out / "work/image.png"
        link.symlink_to(private)
        self.assertEqual(allowed(link), "deny")
        clip.write_bytes(b"plain text")
        self.assertEqual(allowed(clip), "deny")

    def test_unpinned_cli(self):
        with patch.object(self.agent, "version", return_value="unverified"):
            with self.assertRaisesRegex(RuntimeError, "1.6.1"):
                self.agent.prepare_adapter(False)

    def test_no_fallback_to_stdout_durations(self):
        (self.ev.trace / "adapter.json").write_text("{}")
        (self.ev.trace / "agent.jsonl").write_text("")
        with self.assertRaisesRegex(ValueError, "provider receipts"):
            list(self.agent.model_requests(self.ev.trace))

    def test_nonterminal_stream_and_model_mismatch(self):
        for data in (
            response()[:-5],
            response(stop=None),
            response(stop="MAX_TOKENS"),
            response().replace(b"gemini-4-neon", b"different-model"),
        ):
            with self.assertRaises(ValueError):
                completion(data, MODEL)
        with self.assertRaises(ValueError):
            check_model(
                MODEL,
                "/v1beta/models/gemini-4-neon:streamGenerateContent?alt=sse",
                dict(generationConfig=dict(thinkingConfig=dict(thinkingLevel="LOW"))),
            )

    def test_missing_usage_does_not_change_the_tool_batch(self):
        data = response("id")
        original = completion(data, MODEL)
        missing = completion(data.replace(b"usageMetadata", b"unreported"), MODEL)
        self.assertEqual(missing[:2], original[:2])
        self.assertEqual(missing[2], {})

    def test_interrupted_cli_cannot_submit(self):
        self.emit()
        self.ev.observe(dict(event="result", result=dict(status="ERROR", finished_reason="interrupted")), 45)
        self.assertFalse(self.ev.ends["r"].final)
        self.assertIn("incomplete_telemetry", self.ev.audit()["failures"])

    def test_failed_attempt_and_retry(self):
        self.prepare()
        self.agent.provider_start("first", 1, BODY)
        self.agent.provider_end("first", 21, 429)
        self.agent.provider_start("second", 71, BODY)
        self.agent.provider_chunk("second", 78, response())
        self.agent.provider_end("second", 98, 200)
        self.assertEqual(
            [(r.id, r.start_ns, r.end_ns, r.status) for r in self.ev.requests()],
            [("first", 1, 21, "failed"), ("second", 71, 98, "completed")],
        )
        self.assertFalse(self.ev.ends["second"].final)

    @unittest.skipUnless(os.getenv("SIMPLE_RUA_CLI_FIXTURES"), "requires installed agy 1.6.1 or 1.6.5")
    def test_real_cli_and_mcp(self):
        self.exercise()

    @unittest.skipUnless(os.getenv("SIMPLE_RUA_CLI_FIXTURES"), "requires installed agy 1.6.1 or 1.6.5")
    def test_real_cli_retry(self):
        self.exercise(retry=True)

    def exercise(self, retry=False):
        bodies, eof, tool_ends = [], [], []
        failed = []
        stack, out = self.stack, self.out

        class Gemini(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if retry and not failed:
                    failed.append(time.monotonic_ns())
                    self.send_response(429)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Retry-After", "1")
                    self.end_headers()
                    self.wfile.write(
                        b'{"error":{"code":429,"status":"RESOURCE_EXHAUSTED","message":"fixture"}}'
                    )
                    return
                bodies.append(body)
                if len(bodies) > 2:
                    self.send_error(400)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(response(None, None, image=True) if len(bodies) == 1 else response())
                self.wfile.flush()
                time.sleep(0.15)  # STOP is not the agy end boundary.
                eof.append(time.monotonic_ns())

        server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Gemini))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.shutdown)
        for name in ("goal", "start"):
            Image.new("RGB", (32, 32), "blue").save(out / f"obs/{name}.png")
        agent = HARNESSES["agy"](
            out, MODEL, None, stack=stack, test_url=f"http://127.0.0.1:{server.server_port}"
        )
        ev = Evaluation(agent, adapter_v1=True)
        with patch.dict(os.environ, dict(HOME=str(out), PATH=os.environ["PATH"]), clear=True):
            launch = agent.instrument(ev.prepare(self.opening))
        config = json.loads((agent.home / ".gemini/config/mcp_config.json").read_text())
        self.assertEqual(config["mcpServers"]["robot"]["timeoutSeconds"], 1800)
        launch.env.update(
            NO_PROXY="127.0.0.1,localhost", HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1"
        )

        source = StreamDecisions(limit_ns=900_000_000_000, evidence=ev)

        def spec():
            if not tool_ends:
                time.sleep(0.16)
                raise ValueError("Actionable tool error")
            return {"ok": True}

        env = SimpleNamespace(
            spec=SimpleNamespace(metadata={"host_timing": 2}, fps=30, tools=(), goals=(), get_robot_spec=spec)
        )
        bridge = Bridge(out, env, lambda *a, **kw: None, shell=True, driver=SimpleNamespace(source=source))
        with (
            bridge.serve() as channel,
            ThreadPoolExecutor(max_workers=1) as pool,
            subprocess.Popen(
                launch.argv,
                env=launch.env,
                cwd=out / "work",
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
            ) as proc,
        ):
            timer = threading.Timer(24, proc.kill)
            timer.start()
            try:
                cli = pool.submit(collect, proc, out / "trace", "agy", bridge.log, agent, True)
                while not cli.done():
                    channel.poll(0.02)
                    if not channel.queue:
                        continue
                    packet = channel.queue.popleft()
                    key = source.begin(source.plan(packet), packet)
                    try:
                        answer = bridge.dispatch(key, packet.tool, packet.args, {})
                    except ValueError as error:
                        answer = dict(error=str(error))
                    source.complete(key, source.starts[key])
                    tool_ends.append(channel.reply(packet, answer))
                self.assertEqual(cli.result(), 0)
            finally:
                if proc.poll() is None:
                    proc.kill()
                timer.cancel()
        markers = agent.probe.read_bytes()
        audit = ev.audit()
        self.assertEqual((ev.trace / "agy-hooks.jsonl").read_bytes(), markers)
        hooks = [json.loads(row) for row in markers.splitlines()]
        self.assertEqual([h["phase"] for h in hooks], ["PreToolUse", "PostToolUse"] * 3)
        self.assertEqual([h["step"] for h in hooks], [i + len(failed) for i in (2, 2, 3, 3, 4, 4)])
        self.assertEqual(hooks[-1]["call_id"], "provider-image")
        self.assertFalse(audit["violations"] or audit["failures"])
        self.assertEqual(len(audit["receipts"]), 2)
        self.assertIn(agent.verified_version, ("1.6.1", "1.6.5"))
        self.assertEqual({r["version_cli"] for r in audit["receipts"]}, {agent.verified_version})
        self.assertEqual(audit["receipts"][0]["thinking_level"], "HIGH")
        self.assertEqual(audit["receipts"][0]["provider_model"], "gemini-4-neon")
        end = source.plan()
        self.assertEqual(end.kind, "finish")
        source.save(ev.trace, end.at)
        self.assertEqual(len(bodies), 2)
        self.assertEqual(sum("inlineData" in p for p in bodies[0]["contents"][0]["parts"]), 2)
        answers = [
            p["functionResponse"]
            for m in bodies[1]["contents"]
            for p in m["parts"]
            if "functionResponse" in p
        ]
        self.assertIn("error", answers[0]["response"])
        self.assertTrue(answers[2]["parts"][0]["inlineData"]["data"])
        *prior, first, last = ev.requests(final=True)
        self.assertEqual(len(prior), int(retry))
        if retry:
            attempt = prior[0]
            self.assertEqual((attempt.status, ev.ends[attempt.id].calls), ("failed", ()))
            self.assertLessEqual(attempt.start_ns, failed[0])
            self.assertLessEqual(failed[0], attempt.end_ns)
            self.assertLess(attempt.end_ns, first.start_ns)
            self.assertEqual(source.groups[1]["delay_ns"], first.start_ns - attempt.end_ns)
        self.assertEqual(ev.ends[first.id].calls, ("tools/0", "tools/1", "provider-image"))
        self.assertTrue(ev.ends[last.id].final)
        self.assertLessEqual(eof[0], first.end_ns)
        self.assertLessEqual(eof[1], last.end_ns)
        self.assertEqual(len(ev.bindings), 3)
        previous = first.end_ns
        for i, (rid, key, at) in enumerate(ev.bindings.values()):
            self.assertEqual((rid, key), (first.id, ev.ends[first.id].calls[i]))
            self.assertEqual(answers[i]["id"], hooks[2 * i]["call_id"])
            self.assertLessEqual(hooks[2 * i]["at_ns"], at)
            self.assertLessEqual(previous, at)
            self.assertLessEqual(at, tool_ends[i])
            previous = ev.deliveries[rid, key]
            self.assertLessEqual(tool_ends[i], previous)
            self.assertEqual(previous, hooks[2 * i + 1]["at_ns"])
        self.assertLessEqual(previous, last.start_ns)
        usage = summarize(list(agent.model_requests(ev.trace)), list(agent.native_usage(ev.trace)))
        self.assertEqual(usage["status"], "partial" if retry else "verified")
        self.assertEqual(usage["completed_totals"], usage["native_totals"])
