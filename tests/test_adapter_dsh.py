"""DSH v1. The opt-in fixture uses the pinned npm CLI, local Messages SSE and real stdio MCP."""

import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

from PIL import Image
from simple_rua.agents.adapter import AllOf, InferenceEnd, ToolCallEmitted, ToolResult
from simple_rua.agents.base import Opening
from simple_rua.agents.dsh import DeepSeek, dsh_profile
from simple_rua.agents.evaluation import Evaluation
from simple_rua.recording.decisions import MissingEvidence
from simple_rua.recording.requests import summarize
from simple_rua.recording.stream import StreamDecisions
from simple_rua.runner import collect
from simple_rua.tools.bridge import Bridge

from gib.agents import check_invocation


class DshTest(unittest.TestCase):
    def setUp(self):
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.stack = self.enterContext(ExitStack())
        for folder in ("work", "obs", "trace", "tmp"):
            (self.out / folder).mkdir()

    def test_profile_and_dependencies(self):
        def config(v1):
            return {
                p["id"]: p
                for patch in dsh_profile({}, "deepseek-flash", "http://127.0.0.1:1", v1=v1)
                for p in patch.get("insert", [patch])
            }

        self.assertIn("llm-pi-ai", config(False))
        profile = config(True)
        self.assertNotIn("llm-pi-ai", profile)
        self.assertEqual(profile["agent-default-model"]["config"]["provider"], "deepseek-official")
        self.assertEqual(profile["mcp-robot"]["config"]["toolCallTimeoutMs"], 1_800_000)
        for name in ("tool-bash", "tool-subagent", "tool-fs", "session-log-deepseek"):
            self.assertTrue(profile[name]["disabled"])
        a, b = (ToolCallEmitted("r", name, "get_robot_spec", i, i) for i, name in enumerate(("a", "b")))
        self.assertEqual(DeepSeek.dispatch_condition(a, ()), InferenceEnd("r"))
        self.assertEqual(DeepSeek.dispatch_condition(b, (a,)), AllOf(InferenceEnd("r"), ToolResult("a")))
        self.assertEqual(DeepSeek.resume_condition(None, (a, b)), AllOf(ToolResult("a"), ToolResult("b")))
        self.assertEqual(DeepSeek.resume_condition(None, ()), AllOf())

    def test_incomplete_evidence_and_terminal(self):
        harness = DeepSeek(self.out, "deepseek-flash", None, stack=self.stack)
        ev = Evaluation(harness, adapter_v1=True)
        harness.final = harness.session_id = harness.turn_end = harness.unavailable = None
        ev.observe(dict(type="session", sessionId="session1"), 0)
        ev.observe(dict(type="tool_call", tool="shell", callId="other"), 1)
        ev.observe(dict(type="tool_result", callId="other", status="completed"), 2)
        self.assertIn("shell", ev.violations)
        self.assertIn("missing_dsh_submission", ev.audit()["failures"])
        self.assertFalse(harness._submitted_v1(dict(type="final", reason=dict(kind="max-tokens"))))
        self.assertTrue(harness._submitted_v1(dict(type="final", reason=dict(kind="completed"))))
        ev.observe(dict(type="status", phase="turn_end", reason=dict(kind="completed")), 2)
        ev.observe(dict(type="final", sessionId="other", reason=dict(kind="completed")), 3)
        with self.assertRaisesRegex(MissingEvidence, "Inconsistent DSH"):
            ev.refresh()

    def test_staged_probe_and_incomplete_tail(self):
        harness = DeepSeek(self.out, "deepseek-flash", None, stack=self.stack)
        self.assertFalse(harness.submitted(dict(type="final", reason=dict(kind="completed"))))
        self.assertFalse(DeepSeek.submitted(dict(type="final", reason=dict(kind="completed"))))
        ev = Evaluation(harness, adapter_v1=True)
        source = StreamDecisions(limit_ns=500, evidence=ev)
        with (ev.trace / "dsh-probe.jsonl").open("w") as probe:

            def send(kind, **fields):
                print(json.dumps(dict(kind=kind, request_id="r", **fields)), file=probe, flush=True)

            send("start", at_ns=1)
            send("call", call_id="a", tool="view_image", at_ns=2, index=0)
            packet = SimpleNamespace(tool="view_image", args={}, sender=dict(rpc_id=3, sent_ns=10))
            source.arrive(packet.sender)
            self.assertEqual(source.plan(packet).kind, "evidence")
            send("end", at_ns=4, calls=["a"])
            self.assertEqual(source.plan(packet).kind, "evidence")
            send("bind", call_id="a", rpc_id=3, sent_ns=6)
            boundary = source.plan(packet)
            self.assertEqual(boundary.at, 5)
            source.complete(source.begin(boundary, packet), boundary.at)
            probe.write('{"kind":"delivered"')
            probe.flush()
            self.assertEqual(source.plan().kind, "evidence")
            self.assertFalse(ev.deliveries)
            with self.assertRaisesRegex(MissingEvidence, "Truncated"):
                ev.refresh(final=True)

    @unittest.skipUnless(os.getenv("SIMPLE_RUA_CLI_FIXTURES"), "requires @deepseek-ai/dsh 0.3.0-rc.3")
    def test_offline_messages(self):
        bodies, begun, pending = [], [], []
        first_call = threading.Event()
        ended_before_eof = []

        class Local(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                if self.path != "/v1/messages":
                    # DSH falls back to an inline image when Files API is unavailable.
                    self.send_error(400)
                    return
                bodies.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                i = len(bodies) - 1
                if i == 0:
                    self.send_response(503)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Retry-After", "0.05")
                    self.end_headers()
                    self.wfile.write(
                        b'{"type":"error","error":{"type":"overloaded_error","message":"retry"}}'
                    )
                    return
                if i > 2:
                    self.send_error(400)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()

                def send(kind, **fields):
                    event = json.dumps(dict(type=kind, **fields))
                    self.wfile.write(f"event: {kind}\ndata: {event}\n\n".encode())
                    self.wfile.flush()

                send(
                    "message_start",
                    message=dict(
                        type="message",
                        id=f"m{i}",
                        role="assistant",
                        model="deepseek-flash",
                        content=[],
                        usage=dict(input_tokens=23, output_tokens=1, service_tier="standard"),
                    ),
                )
                for j in range(4 if i == 1 else 1):
                    if i == 1:
                        block = dict(
                            type="tool_use", id=f"call_{j}", name="mcp__robot__get_robot_spec", input={}
                        )
                        delta = dict(type="input_json_delta", partial_json="{}")
                        if j == 2:
                            block["name"] = "mcp__robot__view_image"
                            delta["partial_json"] = json.dumps(dict(path="../obs/start.png"))
                        if j == 3:
                            block["name"] = "mcp__robot__nonexistent"
                    else:
                        block, delta = (
                            dict(type="text", text=""),
                            dict(type="text_delta", text="Private text"),
                        )
                    send("content_block_start", index=j, content_block=block)
                    send("content_block_delta", index=j, delta=delta)
                    send("content_block_stop", index=j)
                    time.sleep(0.035)
                send(
                    "message_delta",
                    delta=dict(stop_reason="tool_use" if i == 1 else "end_turn"),
                    usage=dict(output_tokens=18),
                )
                send("message_stop")
                if i == 1:
                    # Do not send EOF until the CLI has proven it consumes message_stop.
                    ended_before_eof.append(first_call.wait(3))

        server = self.stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Local))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.stack.callback(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}"
        h = DeepSeek(self.out, "deepseek-flash", "high", stack=self.stack, test_url=url)
        ev = Evaluation(h, adapter_v1=True)
        source = StreamDecisions(limit_ns=60_000_000_000, evidence=ev)
        Image.new("RGB", (24, 24)).save(self.out / "obs/start.png")
        launch = ev.prepare(
            Opening("Test", {}, ("get_robot_spec", "view_image"), dict(image_path="../obs/start.png"))
        )

        def log(event, **x):
            if event == "tool.begin":
                packet = SimpleNamespace(sender=x, tool=x["tool"], args=x["arguments"])
                source.arrive(x)
                boundary = source.plan(packet)
                self.assertEqual(boundary.kind, "dispatch")
                self.assertEqual(source.begin(boundary, packet), x["id"])
                begun.append((x["rpc_id"], x["sent_ns"]))
                pending.append((len(ev.ends), len(ev.bindings), len(ev.deliveries)))
                first_call.set()
            elif event == "tool.end":
                source.complete(x["id"], source.starts[x["id"]])

        def spec():
            if len(begun) == 1:
                time.sleep(0.08)
                return {}
            raise ValueError("Actionable tool error")

        instance = SimpleNamespace(
            metadata={"host_timing": 2}, fps=30, tools=(), goals=(), get_robot_spec=spec
        )
        self.stack.enter_context(Bridge(self.out, SimpleNamespace(spec=instance), log, shell=True).serve())
        with subprocess.Popen(
            launch.argv,
            env=launch.env,
            cwd=self.out / "work",
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
        ) as proc:
            timer = threading.Timer(60, proc.kill)
            timer.start()
            try:
                self.assertEqual(collect(proc, ev.trace, h.name, log, h, True), 0)
            finally:
                timer.cancel()

        self.assertEqual(ended_before_eof, [True])
        self.assertEqual(pending, [(2, 1, 0), (2, 2, 1), (2, 3, 2)])
        end = source.plan()
        self.assertEqual(end.kind, "finish")
        source.save(ev.trace, end.at)
        report = ev.audit()
        meta = dict(agent=h.name, model=h.model, effort=h.effort, fast=False)
        self.assertTrue(check_invocation(meta, dict(meta, fixture=True, argv=launch.argv), report))
        self.assertEqual([r["status"] for r in report["receipts"]], ["failed", "completed", "completed"])
        self.assertEqual(report["service_tier"], "standard")
        self.assertEqual([r["tier"] for r in report["receipts"]], [None, "standard", "standard"])
        self.assertEqual(
            [r["response_model"] for r in report["receipts"]], [None, "deepseek-flash", "deepseek-flash"]
        )
        self.assertEqual(len(bodies), 3)
        for body in bodies:
            self.assertEqual(body["model"], "deepseek-flash")
            self.assertEqual(body["thinking"]["type"], "enabled")
            self.assertEqual(body["output_config"]["effort"], "high")
        self.assertIn("Actionable tool error", json.dumps(bodies[2]["messages"]))
        self.assertIn("unknown tool", json.dumps(bodies[2]["messages"]))
        self.assertIn('"type": "image"', json.dumps(bodies[2]["messages"]))
        failed, first, second = ev.requests(final=True)
        self.assertEqual(failed.status, "failed")
        self.assertLess(failed.end_ns, first.start_ns)
        self.assertEqual(ev.ends[first.id].calls, ("call_0", "call_1", "call_2"))
        self.assertTrue(ev.ends[second.id].final)
        self.assertTrue(ev.calls[first.id][2].upper_bound)
        self.assertEqual(ev.calls[first.id][2].at_ns, first.end_ns)
        previous = first.end_ns
        blocked = 0
        for i, (rpc, arrived) in enumerate(begun):
            rid, cid, sent = ev.bindings[rpc]
            self.assertEqual((rid, cid), (first.id, f"call_{i}"))
            self.assertLessEqual(previous, sent)
            self.assertLessEqual(sent, arrived)
            previous = ev.deliveries[rid, cid]
            self.assertLessEqual(arrived, previous)
            blocked += previous - sent
        self.assertLessEqual(previous, second.start_ns)
        self.assertEqual(end.at, second.end_ns - failed.start_ns - blocked)
        records = list(h.model_requests(ev.trace))
        self.assertEqual([r.status for r in records], ["failed", "completed", "completed"])
        native = list(h.native_usage(ev.trace))
        self.assertEqual(native[0], {})  # Failed first attempt makes the step total unknown.
        self.assertEqual(summarize(records, native)["status"], "partial")
        self.assertEqual(summarize(records[-1:], native[-1:])["status"], "verified")
        for name in ("dsh-probe.jsonl", "dsh-requests.jsonl"):
            text = (ev.trace / name).read_text()
            for secret in ("Private text", "Actionable tool error", "local-fixture", "partial_json"):
                self.assertNotIn(secret, text)
        ev.deliveries.pop((first.id, "call_0"))
        self.assertIn("incomplete_dsh_tools", ev.audit()["failures"])
