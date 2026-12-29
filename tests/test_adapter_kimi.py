"""Kimi Code 2.11.1 integration. No provider credentials or external inference."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

from PIL import Image
from simple_rua.agents.adapter import (
    AllOf,
    InferenceEnd,
    InferenceEnded,
    InferenceStarted,
    ToolCallEmitted,
    ToolResult,
)
from simple_rua.agents.base import Opening
from simple_rua.agents.evaluation import Evaluation
from simple_rua.agents.kimi import Kimi
from simple_rua.recording.decisions import MissingEvidence
from simple_rua.recording.requests import summarize
from simple_rua.recording.stream import StreamDecisions
from simple_rua.runner import collect
from simple_rua.tools.bridge import Bridge


class KimiPolicy(unittest.TestCase):
    def session(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (root / "trace").mkdir()
        agent = Kimi(root, "kimi-k2.5", None, stack=self.enterContext(ExitStack()))
        ev = Evaluation(agent, adapter_v1=True)
        ev.tools = ("view_image", "observe")
        agent._calls, agent._results, agent._pending = [], [], {}
        ev.observe(dict(type="system.version", version="2.11.1"), 1)
        return ev

    def test_gates(self):
        agent = Kimi(Path(), "kimi-k2.5", None, stack=self.enterContext(ExitStack()))
        a, b = [ToolCallEmitted("req", name, "observe", 2, i, True) for i, name in enumerate(("a", "b"))]
        self.assertEqual(agent.dispatch_condition(a, ()), InferenceEnd("req"))
        self.assertEqual(agent.dispatch_condition(b, (a,)), AllOf(InferenceEnd("req"), ToolResult("a")))
        self.assertEqual(agent.resume_condition(None, (a, b)), AllOf(ToolResult("a"), ToolResult("b")))
        with self.assertRaises(ValueError):
            Kimi.options("kimi-k2.5", "high")
        with self.assertRaises(ValueError):
            Kimi.check_launch(["kimi", "--yolo"], "kimi-k2.5", None)

    def test_missing_delivery_and_submission(self):
        ev = self.session()
        ev.emit(InferenceStarted("req", 2))
        ev.emit(ToolCallEmitted("req", "a", "view_image", 5, 0, True))
        ev.emit(InferenceEnded("req", 5, ("a",)))
        ev.bind("a", 4, 6, request_id="req")
        self.assertEqual(
            set(ev.audit()["failures"]),
            {"missing_kimi_submission", "incomplete_kimi_tools", "incomplete_kimi_evidence"},
        )

    @staticmethod
    def tool(cid, args="{}", name="observe"):
        fn = dict(name="mcp__robot__" + name, arguments=args)
        return dict(id=cid, type="function", function=fn)

    def test_pending_notifications(self):
        ev = self.session()
        original = [self.tool("a"), self.tool("b", '{"x": 1.0, "path": "p"}')]
        ev.observe(dict(role="assistant", tool_calls=original), 2)
        ev.observe(dict(role="tool", tool_call_id="a"), 3)
        repeated = dict(role="assistant", tool_calls=[self.tool("b", '{"path":"p","x":1}')])
        ev.observe(repeated, 4)
        ev.refresh()
        self.assertEqual(len(ev.harness._calls), 2)
        ev.observe(repeated, 5)
        with self.assertRaisesRegex(MissingEvidence, "Conflicting Kimi"):
            ev.refresh()

    def test_changed_notification(self):
        for changed in (
            self.tool("b", '{"x":2}'),
            self.tool("b", '{"x":true}'),
            self.tool("b", '{"x":1.00000000000000000001}'),
            self.tool("b", '{"x":1}', "view_image"),
        ):
            with self.subTest(changed=changed):
                ev = self.session()
                ev.observe(
                    dict(role="assistant", tool_calls=[self.tool("a"), self.tool("b", '{"x": 1.0}')]), 2
                )
                ev.observe(dict(role="tool", tool_call_id="a"), 3)
                ev.observe(dict(role="assistant", tool_calls=[changed]), 4)
                with self.assertRaisesRegex(MissingEvidence, "Conflicting Kimi"):
                    ev.refresh()

    def test_real_execution_cannot_repeat(self):
        ev = self.session()
        ev.emit(InferenceStarted("req", 2))
        ev.emit(ToolCallEmitted("req", "a", "observe", 5, 0, True))
        ev.emit(InferenceEnded("req", 5, ("a",)))
        ev.bind("a", 4, 6, request_id="req")
        ev.delivered("a", 7, request_id="req")
        ev.observe(dict(role="assistant", tool_calls=[self.tool("a")]), 8)
        ev.observe(dict(role="tool", tool_call_id="a"), 9)
        self.assertNotIn("incomplete_kimi_tools", ev.audit()["failures"])
        ev.bind("a", 5, 10, request_id="req")
        self.assertIn("incomplete_kimi_tools", ev.audit()["failures"])
        ev.observe(dict(role="tool", tool_call_id="a"), 11)
        with self.assertRaisesRegex(MissingEvidence, "Unexpected Kimi tool result"):
            ev.refresh()

    @unittest.skipUnless(sys.platform == "linux", "native Node timing currently requires Linux")
    def test_reject_changed_cli_before_launch(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for directory in ("trace", "work", "obs", "dist"):
            (root / directory).mkdir()
        (root / "package.json").write_text(
            json.dumps(
                {"name": "@moonshot-ai/kimi-code", "version": "2.11.1", "bin": {"kimi": "./dist/main.mjs"}}
            )
        )
        executable = root / "dist/main.mjs"
        executable.write_text("throw new Error('unexpected executable')")
        executable.chmod(0o700)
        (root / "kimi").symlink_to(executable)
        Image.new("RGB", (16, 16)).save(root / "obs/start.png")
        agent = Kimi(
            root,
            "kimi-k2.5",
            None,
            stack=self.enterContext(ExitStack()),
            test_url="http://127.0.0.1:1",
            cli_path=str(root),
        )
        ev = Evaluation(agent, adapter_v1=True)
        with self.assertRaisesRegex(ValueError, "Unexpected .*dist/main.mjs"):
            ev.prepare(Opening("Check", {}, ("view_image",), {"image_path": "../obs/start.png"}))


@unittest.skipUnless(
    (os.getenv("SIMPLE_RUA_KIMI_FIXTURE") or os.getenv("SIMPLE_RUA_CLI_FIXTURES")) and shutil.which("kimi"),
    "requires the pinned Kimi Code CLI",
)
class KimiFixture(unittest.TestCase):
    def exercise(self, *, cut=False, truncate=False, count=2):
        out = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        stack = self.enterContext(ExitStack())
        for folder in ("trace", "work", "obs", "tmp"):
            (out / folder).mkdir()
        for i, label in enumerate(("start", "a", "b")):
            Image.new("RGB", (64, 64), (0, 90 * i, 0)).save(out / f"obs/{label}.png")
        opening = Opening(
            "Inspect the robot images",
            {},
            ("view_image",),
            {"image_path": "../obs/start.png"},
            tuple(dict(index=i, label=k, image_path=f"../obs/{k}.png") for i, k in enumerate("ab")),
        )
        bodies, eof, rpc = [], [], []

        class Local(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                if self.path != "/v1/chat/completions" or len(bodies) >= 2:
                    self.send_error(400)
                    return
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                bodies.append(body)
                i = len(bodies)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Transfer-Encoding", "chunked")
                self.send_header("X-Request-Id", f"test_{i}")
                self.end_headers()

                def frame(data):
                    content = f"data: {data}\n\n".encode()
                    self.wfile.write(f"{len(content):x}\r\n".encode() + content + b"\r\n")
                    self.wfile.flush()

                def chunk(delta=None, finish=None, usage=None):
                    row = dict(
                        id=f"chatcmpl-{i}",
                        object="chat.completion.chunk",
                        model=body["model"],
                        created=int(time.time()),
                        choices=[dict(index=0, delta=delta or {}, finish_reason=finish)],
                    )
                    if usage:
                        row.update(usage=usage, choices=[])
                    frame(json.dumps(row))

                if i == 1 and not truncate:
                    for j in range(count):
                        fn = dict(
                            name="mcp__robot__view_image", arguments=json.dumps(dict(path="../obs/start.png"))
                        )
                        delta = dict(tool_calls=[dict(index=j, id=f"call_{j}", type="function", function=fn)])
                        if not j:
                            delta["role"] = "assistant"
                        chunk(delta)
                else:
                    chunk(dict(role="assistant", content="Done."))
                if i == 2 or not cut:
                    chunk(finish="length" if truncate else "tool_calls" if i == 1 else "stop")
                    chunk(usage=dict(prompt_tokens=10, completion_tokens=3, total_tokens=13))
                    frame("[DONE]")
                time.sleep(0.12)
                eof.append(time.monotonic_ns())
                self.wfile.write(b"0\r\n\r\n")

        def log(event, **row):
            if event == "tool.begin":
                packet = SimpleNamespace(sender=row, tool=row["tool"], args=row["arguments"])
                source.arrive(packet.sender)
                source.begin(source.plan(packet), packet)
                self.assertEqual(source.plan().kind, "result")
                rpc.append((row["rpc_id"], row["sent_ns"], len(ev.calls["kimi-1"]), ev.ends["kimi-1"].calls))
                time.sleep(0.08)
            elif event == "tool.end":
                source.complete(row["id"], source.starts[row["id"]])

        server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Local))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.shutdown)
        agent = Kimi(out, "kimi-k2.5", None, stack=stack, test_url=f"http://127.0.0.1:{server.server_port}")
        ev = Evaluation(agent, adapter_v1=True)
        source = StreamDecisions(limit_ns=60_000_000_000, evidence=ev)
        launch = ev.prepare(opening)
        agent.check_launch(launch.argv, agent.model, agent.effort)
        spec = SimpleNamespace(metadata={"host_timing": 2}, fps=30, tools=(), goals=())
        with (
            Bridge(out, SimpleNamespace(spec=spec), log, shell=True).serve(),
            subprocess.Popen(
                launch.argv,
                env=launch.env,
                cwd=out / "work",
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
            ) as proc,
        ):
            timer = threading.Timer(18, proc.kill)
            timer.start()
            try:
                code = collect(proc, out / "trace", agent.name, log, agent, True)
            finally:
                timer.cancel()
        audit = ev.audit()
        self.assertEqual(code, 0)
        self.assertEqual(audit["failures"], [])
        self.assertEqual(audit["violations"], [])
        self.assertEqual(len(bodies), 2)
        self.assertEqual(len(audit["receipts"]), 1 if cut else 2)
        self.assertEqual(json.dumps(bodies[0]["messages"]).count("data:image/png"), 3)
        self.assertTrue(ev.ends["kimi-2"].final)
        finish = source.plan()
        self.assertEqual(finish.kind, "finish")
        waits = sum(ev.deliveries[rid, cid] - sent for rid, cid, sent in ev.bindings.values())
        self.assertEqual(finish.at, ev.ends["kimi-2"].at_ns - ev.starts["kimi-1"].at_ns - waits)
        source.save(ev.trace, finish.at)
        program = json.loads((ev.trace / "decisions.json").read_text())
        frozen = StreamDecisions(limit_ns=source.limit, frozen=program["requests"])
        for group in program["requests"]:
            for call in group["calls"]:
                packet = SimpleNamespace(tool=call["tool"], args=call["arguments"])
                key = frozen.begin(frozen.plan(packet), packet)
                frozen.complete(key, frozen.starts[key])
        self.assertEqual(frozen.plan(), finish)
        self.assertEqual(frozen.starts, source.starts)
        for i, end in enumerate(eof, 1):
            self.assertGreaterEqual(ev.ends[f"kimi-{i}"].at_ns, end)
        return ev, bodies, rpc

    def test_normal(self):
        ev, bodies, rpc = self.exercise()
        first = ev.ends["kimi-1"]
        usage = summarize(list(Kimi.model_requests(ev.trace)), list(Kimi.native_usage(ev.trace)))
        self.assertEqual(usage["status"], "verified")
        self.assertEqual(usage["completed_totals"], dict(input_tokens=20, output_tokens=6))
        previous = first.at_ns
        self.assertEqual(first.calls, ("call_0", "call_1"))
        self.assertEqual(len(rpc), 2)
        for i, (rpc_id, stamp, count, calls) in enumerate(rpc):
            self.assertEqual((count, calls), (2, first.calls))
            rid, cid, sent = ev.bindings[rpc_id]
            self.assertEqual((rid, cid), ("kimi-1", calls[i]))
            self.assertTrue(ev.calls[rid][i].upper_bound)
            self.assertEqual(ev.calls[rid][i].at_ns, first.at_ns)
            self.assertLessEqual(previous, sent)
            self.assertLessEqual(sent, stamp)
            previous = ev.deliveries[(rid, cid)]
            self.assertGreater(previous, stamp + 70_000_000)
        self.assertGreaterEqual(ev.starts["kimi-2"].at_ns, previous)
        results = [r["tool_call_id"] for r in bodies[1]["messages"] if r["role"] == "tool"]
        self.assertEqual(results, list(first.calls))
        self.assertEqual(json.dumps(bodies[1]["messages"]).count("data:image/png"), 5)

    def test_four_calls(self):
        ev, bodies, rpc = self.exercise(count=4)
        with (ev.trace / "agent.jsonl").open() as stream:
            notifications = [
                c["id"] for row in map(json.loads, stream) for c in row["event"].get("tool_calls", ())
            ]
        ids = [f"call_{i}" for i in range(4)]
        self.assertEqual(notifications, [*ids, "call_2", "call_3"])
        self.assertEqual([ev.bindings[sender][:2] for sender, *_ in rpc], [("kimi-1", c) for c in ids])
        self.assertEqual([m["tool_call_id"] for m in bodies[1]["messages"] if m["role"] == "tool"], ids)

    def test_cut(self):
        ev, _, rpc = self.exercise(cut=True)
        self.assertEqual(rpc, [])
        self.assertEqual(ev.ends["kimi-1"].outcome, "failed")
        self.assertFalse(ev.ends["kimi-1"].final)
        self.assertEqual(ev.ends["kimi-1"].calls, ())

    def test_truncated_answer_cannot_submit(self):
        with self.assertRaisesRegex(MissingEvidence, "Uncertified Kimi completion"):
            self.exercise(truncate=True)
