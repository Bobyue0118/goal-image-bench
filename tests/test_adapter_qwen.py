"""Qwen Code 0.34.0. Set QWEN_ADAPTER_CLI to the pinned npm executable for real local fixtures."""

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
from simple_rua.agents.evaluation import Evaluation
from simple_rua.agents.qwen import Qwen
from simple_rua.recording.decisions import MissingEvidence
from simple_rua.recording.requests import summarize
from simple_rua.recording.stream import StreamDecisions
from simple_rua.runner import collect
from simple_rua.tools.bridge import Bridge


class QwenAdapter(unittest.TestCase):
    def setUp(self):
        self.stack = self.enterContext(ExitStack())
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        for name in ("work", "trace", "obs", "bin"):
            (self.root / name).mkdir()
        self.opening = Opening(
            "Inspect twice.",
            {},
            ("view_image",),
            {"image_path": "../obs/start.png"},
            (dict(index=1, image_path="../obs/goal.png", label="final"),),
        )

    def session(self, port=1):
        path = os.pathsep.join((str(self.root / "bin"), os.environ["PATH"]))
        harness = Qwen(
            self.root,
            "qwen3.6-plus",
            None,
            stack=self.stack,
            test_url=f"http://127.0.0.1:{port}",
            cli_path=path,
        )
        return Evaluation(harness, adapter_v1=True)

    def test_conditions(self):
        agent = self.session().harness
        a, b = (ToolCallEmitted("r", str(i), "view_image", 11, i, True) for i in range(2))
        self.assertEqual(agent.dispatch_condition(a, ()), InferenceEnd("r"))
        self.assertEqual(agent.dispatch_condition(b, (a,)), AllOf(InferenceEnd("r"), ToolResult("0")))
        self.assertEqual(agent.resume_condition(None, (a, b)), AllOf(ToolResult("0"), ToolResult("1")))

    def test_terminal_reason_and_permissions(self):
        ev = self.session()
        event = dict(
            type="result",
            subtype="success",
            is_error=False,
            terminal_reason="completed",
            result="Done.",
            permission_denials=[],
            session_id="fixture",
        )
        self.assertTrue(ev.harness.valid_submission(event))
        self.assertFalse(ev.harness.valid_submission(dict(event, permission_denials=["view_image"])))
        for reason in ("model_refusal", "max_tokens", "user_prompt_blocked", None):
            self.assertFalse(ev.harness.valid_submission(dict(event, terminal_reason=reason)))
        ev.harness.final_seen = False
        ev.harness.session_id = "fixture"
        ev.tools = self.opening.tools
        ev.observe(
            dict(
                type="assistant",
                session_id="fixture",
                message={"content": [{"type": "tool_use", "name": "read_file"}]},
            ),
            0,
        )
        self.assertEqual(ev.violations, {"read_file"})
        ev.observe(dict(event, terminal_reason="model_refusal"), 1)
        with self.assertRaisesRegex(MissingEvidence, "submission"):
            ev.refresh()

    def test_wrong_version(self):
        binary = self.root / "bin/qwen"
        binary.touch(mode=0o700)
        (binary.parent / "package.json").write_text(
            json.dumps(dict(name="@qwen-code/qwen-code", version="0.33.0", bin="qwen"))
        )
        with self.assertRaisesRegex(ValueError, "0.34.0"):
            self.session().prepare(self.opening)

    def test_delayed_probe(self):
        ev = self.session()
        path = ev.trace / "qwen-probe.jsonl"
        path.write_bytes(b'{"kind":"start"')
        self.assertFalse(ev.requests())
        with path.open("ab") as probe:
            probe.write(b',"request_id":"r","at_ns":10}\n')
        (request,) = ev.requests()
        self.assertEqual((request.start_ns, request.end_ns, request.status), (10, None, "partial"))
        self.assertEqual(ev.requests(), (request,))
        with path.open("ab") as probe:
            probe.write(b'{"kind":"end","request_id":"r","at_ns":11,"calls":[]}\n')
        self.assertEqual(ev.requests()[0].end_ns, 11)
        self.assertFalse(ev.ends["r"].final)

    def test_partial_evidence_cannot_close(self):
        ev = self.session()
        (ev.trace / "qwen-probe.jsonl").write_bytes(b'{"kind":"start"')
        self.assertFalse(ev.requests())
        with self.assertRaises(MissingEvidence):
            ev.refresh(final=True)

    @unittest.skipUnless(os.environ.get("QWEN_ADAPTER_CLI"), "requires Qwen Code npm 0.34.0")
    def test_local_cli(self):
        self.exercise()

    @unittest.skipUnless(os.environ.get("QWEN_ADAPTER_CLI"), "requires Qwen Code npm 0.34.0")
    def test_local_cli_retry(self):
        self.exercise("retry")

    @unittest.skipUnless(os.environ.get("QWEN_ADAPTER_CLI"), "requires Qwen Code npm 0.34.0")
    def test_local_cli_cut_stream(self):
        self.exercise("cut")

    def exercise(self, mode="normal"):
        (self.root / "bin/qwen").symlink_to(Path(os.environ["QWEN_ADAPTER_CLI"]).resolve())
        for i, file in enumerate(self.opening.images):
            Image.new("RGB", (64, 64), (0, 90 * i, 0)).save(self.root / "work" / file)
        requests, dispatch, gates = [], [], []

        class Local(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(body)
                i = len(requests)
                if self.path != "/v1/chat/completions" or i > 3:
                    self.send_error(400)
                    return
                if i == 1 and mode == "retry":
                    self.send_response(429)
                    self.send_header("Retry-After", "0.1")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()

                def send(payload):
                    data = f"data: {payload}\n\n".encode()
                    self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
                    self.wfile.flush()

                def delta(content, reason=None):
                    choice = dict(index=0, delta=content, finish_reason=reason)
                    send(
                        json.dumps(
                            dict(
                                id=f"chatcmpl-{i}",
                                object="chat.completion.chunk",
                                model=body["model"],
                                choices=[choice],
                                created=1,
                            )
                        )
                    )

                tool_round = i == 1 + (mode == "retry")
                if tool_round:
                    for j in range(2):
                        fn = dict(name="mcp__robot__view_image", arguments='{"path":"../obs/goal.png"}')
                        call = dict(index=j, id=f"call_{j}", type="function", function=fn)
                        delta(dict(role="assistant", tool_calls=[call]))
                else:
                    delta(dict(role="assistant", content="Submitted."))
                if not (mode == "cut" and i == 1):
                    delta({}, "tool_calls" if tool_round else "stop")
                    usage = dict(prompt_tokens=20, completion_tokens=2, total_tokens=22)
                    send(
                        json.dumps(
                            dict(
                                id=f"chatcmpl-{i}",
                                object="chat.completion.chunk",
                                model=body["model"],
                                choices=[],
                                usage=usage,
                                created=1,
                            )
                        )
                    )
                    send("[DONE]")
                if tool_round:
                    time.sleep(0.15)
                gates.append(time.monotonic_ns())
                self.wfile.write(b"0\r\n\r\n")

        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), Local))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        ev = self.session(server.server_port)
        agent = ev.harness
        launch = agent.instrument(ev.prepare(self.opening))
        launch.env["NODE_DISABLE_COMPILE_CACHE"] = "1"
        agent.check_launch(launch.argv, agent.model, agent.effort)
        self.assertEqual(launch.image_delivery, "robot_paths")
        source = StreamDecisions(limit_ns=60_000_000_000, evidence=ev)

        def log(event, **row):
            if event == "tool.begin":
                packet = SimpleNamespace(sender=row, tool=row["tool"], args=row["arguments"])
                source.arrive(row)
                source.begin(source.plan(packet), packet)
                dispatch.append((row["rpc_id"], tuple(ev.ends.values()), tuple(ev.bindings), row["sent_ns"]))
                if len(dispatch) == 1:
                    time.sleep(0.1)
            if event == "tool.end":
                source.complete(row["id"], source.starts[row["id"]])

        spec = SimpleNamespace(metadata={"host_timing": 2}, tools=(), fps=30, goals=())
        with (
            Bridge(self.root, SimpleNamespace(spec=spec), log, shell=False).serve(),
            (ev.trace / "stderr.log").open("w+b") as stderr,
            subprocess.Popen(
                launch.argv,
                cwd=self.root / "work",
                env=launch.env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=stderr,
            ) as proc,
        ):
            timer = threading.Timer(25, proc.kill)
            timer.start()
            try:
                code = collect(proc, ev.trace, "qwen", log, agent, True)
                if code:
                    stderr.seek(max(0, stderr.tell() - 2200))
                    self.fail(stderr.read().decode(errors="replace"))
            finally:
                timer.cancel()

        result = ev.audit()
        self.assertFalse(result["violations"] or result["failures"], result)
        attempts = ev.requests(final=True)
        end = source.plan()
        self.assertEqual(end.kind, "finish")
        source.save(ev.trace, end.at)

        # Serial zero-cost tools exclude exactly their send-to-delivery intervals.
        excluded = sum(ev.deliveries[rid, cid] - sent for rid, cid, sent in ev.bindings.values())
        self.assertEqual(end.at, attempts[-1].end_ns - attempts[0].start_ns - excluded)
        frozen = json.loads((ev.trace / "decisions.json").read_text())["requests"]
        replay = StreamDecisions(limit_ns=source.limit, frozen=frozen)
        for row in frozen:
            for call in row["calls"]:
                packet = SimpleNamespace(tool=call["tool"], args=call["arguments"])
                step = replay.plan(packet)
                replay.complete(replay.begin(step, packet), step.at)
        self.assertEqual((replay.plan(), replay.starts), (end, source.starts))
        self.assertEqual(len(attempts), len(requests))
        prompt = json.dumps(requests[0]["messages"])
        self.assertLess(prompt.index("../obs/goal.png"), prompt.index("../obs/start.png"))
        self.assertEqual([r.id for r in agent.model_requests(ev.trace)], [r.id for r in attempts])
        self.assertEqual(
            list(agent.model_requests(ev.trace))[-1].usage, {"input_tokens": 20, "output_tokens": 2}
        )
        usage = summarize(list(agent.model_requests(ev.trace)), list(agent.native_usage(ev.trace)))
        self.assertEqual(usage["status"], "verified" if mode == "normal" else "partial", usage)
        if mode != "normal":
            self.assertEqual(attempts[0].status, "failed")
            self.assertLess(attempts[0].end_ns, attempts[1].start_ns)
            self.assertEqual(ev.ends[attempts[0].id].calls, ())
        if mode == "cut":
            self.assertEqual(len(attempts), 2)
            self.assertEqual(len(result["receipts"]), 1)
            self.assertFalse(dispatch)
            return
        self.assertEqual(len(result["receipts"]), 2)
        self.assertEqual(len(requests), 2 + (mode == "retry"))
        self.assertEqual(json.dumps(requests[-1]["messages"]).count("data:image/png"), 2)
        self.assertEqual(
            [m["tool_call_id"] for m in requests[-1]["messages"] if m["role"] == "tool"], ["call_0", "call_1"]
        )
        first, second = attempts[-2:]
        self.assertTrue(ev.ends[second.id].final)
        self.assertGreaterEqual(first.end_ns, gates[0])
        self.assertEqual(len(dispatch), 2)
        self.assertEqual(dispatch[0][1][-1].calls, ("call_0", "call_1"))
        self.assertNotEqual(dispatch[0][0], dispatch[1][0])
        previous = first.end_ns
        for index, (rpc, _, observed, ingress) in enumerate(dispatch):
            call_id = f"call_{index}"
            call = ev.calls[first.id][index]
            self.assertTrue(call.upper_bound)
            self.assertEqual(call.at_ns, first.end_ns)
            self.assertIn(rpc, observed)
            req, cid, sent = ev.bindings[rpc]
            self.assertEqual((req, cid), (first.id, call_id))
            self.assertGreaterEqual(sent, previous)
            self.assertLessEqual(sent, ingress)
            previous = ev.deliveries[first.id, call_id]
            self.assertGreaterEqual(previous, ingress + (90_000_000 if index == 0 else 0))
        self.assertGreaterEqual(second.start_ns, previous)
        del ev.deliveries[first.id, "call_0"]
        with self.assertRaisesRegex(MissingEvidence, "delivery"):
            source.save(ev.trace, end.at)
        agent.receipts(False)
        self.assertIn("incomplete_qwen_tools", ev.failures)
        path = ev.trace / "qwen-requests.jsonl"
        path.write_text(path.read_text().replace(agent.model, "other-model"))
        agent.receipts(False)
        self.assertIn("invalid_qwen_receipts", ev.failures)
