"""OpenCode Adapter v1. Set SIMPLE_RUA_CLI_FIXTURES=1 for the real CLI with a local model stub."""

import json
import os
import subprocess
import sys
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
from simple_rua.agents.adapter import AllOf, InferenceEnd, ToolCallEmitted, ToolResult
from simple_rua.agents.base import Opening
from simple_rua.agents.evaluation import Evaluation
from simple_rua.agents.opencode import OpenCode
from simple_rua.recording.decisions import MissingEvidence
from simple_rua.recording.requests import export_requests
from simple_rua.recording.stream import StreamDecisions
from simple_rua.runner import collect

# Hold the first RPC and deliver the second result first. Include the transport ID
# so the subsequent *model request* independently verifies both associations.
MCP = """
import json, sys, time
from pathlib import Path
root = Path(sys.argv[1])
held = None
def reply(rpc, data):
    print(json.dumps(dict(jsonrpc="2.0", id=rpc, result=data)), flush=True)

for line in sys.stdin:
    req = json.loads(line)
    if "id" not in req:
        continue
    rpc = req["id"]
    if req["method"] == "initialize":
        reply(rpc, dict(protocolVersion=req["params"]["protocolVersion"], capabilities={"tools":{}},
                        serverInfo=dict(name="robot", version="1")))
    elif req["method"] == "tools/list":
        reply(rpc, dict(tools=[dict(name="get_robot_spec", inputSchema=dict(type="object",properties={}))]))
    elif req["method"] == "tools/call":
        assert req["params"]["arguments"] == {}
        with (root / "incoming.jsonl").open("a") as log:
            print(json.dumps(dict(rpc_id=rpc, sent_ns=time.monotonic_ns())), file=log)
        if held is None:
            held = rpc
            continue
        for _ in range(400):
            if (root / "release").is_file():
                break
            time.sleep(.005)
        else:
            raise AssertionError("End evidence required before any tool result")
        for key in (rpc, held):
            reply(key, dict(content=[dict(type="text", text="response-" + str(key))]))
            time.sleep(.08)
    else:
        reply(rpc,{})
"""


class OpenCodeAdapter(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.stack = self.enterContext(ExitStack())
        for sub in ("trace", "work", "obs"):
            (self.root / sub).mkdir()
        self.opening = Opening("Inspect twice.", {}, ("get_robot_spec",), {"image_path": "../obs/start.png"})
        self.probe = self.root / "trace/opencode-probe.jsonl"

    def session(self, port=1):
        url = f"http://127.0.0.1:{port}"
        harness = OpenCode(self.root, "fixture/vision", None, stack=self.stack, test_url=url)
        return Evaluation(harness, adapter_v1=True)

    def test_batch(self):
        session = self.session()
        a, b = (ToolCallEmitted("r", x, "get_robot_spec", 15, i, True) for i, x in enumerate(("a", "b")))
        self.assertEqual(session.harness.dispatch_condition(a, ()), InferenceEnd("r"))
        self.assertEqual(session.harness.dispatch_condition(b, (a,)), InferenceEnd("r"))
        gate = session.harness.resume_condition(None, (a, b))
        self.assertEqual(gate, AllOf(ToolResult("a"), ToolResult("b")))

    def test_version_required(self):
        ev = self.session()
        with patch.object(ev.harness, "version", return_value="opencode v2.6.4"):
            with self.assertRaisesRegex(ValueError, "2.6.3"):
                ev.prepare(self.opening)

    def test_restricted_tools(self):
        ev = self.session()
        ev.tools = self.opening.tools
        ev.observe(dict(type="tool_use", part=dict(tool="bash")), 2)
        self.assertEqual(ev.violations, {"bash"})
        with self.assertRaisesRegex(ValueError, "tool list"):
            ev.harness.provider_start("q", 4, {"model": "vision", "tools": []})
        with self.assertRaisesRegex(ValueError, "robot profile"):
            OpenCode.check_launch(["opencode", "run", "--model", "gib/vision"], "fixture/vision", None)

    def test_v1_never_uses_http_eof_as_a_native_receipt(self):
        trace = self.root / "trace"
        raw = dict(id="http", model="fixture/vision", start_ns=1, end_ns=1_000_000_000, status="completed")
        (trace / "opencode-provider.jsonl").write_text(json.dumps(raw) + "\n")
        self.assertEqual(next(OpenCode.model_requests(trace)).end_ns, raw["end_ns"])
        (trace / "adapter.json").write_text('{"version":1,"harness":"opencode"}')
        self.assertEqual(list(OpenCode.model_requests(trace)), [])
        (trace / "opencode-requests.jsonl").write_text(json.dumps(raw))
        with self.assertRaisesRegex(ValueError, "Truncated"):
            list(OpenCode.model_requests(trace))

    def test_no_submission_on_exit_or_partial_record(self):
        ev = self.session()
        self.assertIn("missing_opencode_attempt", ev.audit()["failures"])
        self.probe.write_text('{"kind":"start","request_id":"q","at_ns":1}\n{"kind":"end"')
        self.assertIsNone(ev.requests()[0].end_ns)
        with self.assertRaises(MissingEvidence):
            ev.refresh(final=True)

    def test_failed_transport_cannot_deliver(self):
        ev = self.session()
        self.probe.write_text('{"kind":"error","reason":"OpenCode MCP transport failure"}\n')
        with self.assertRaisesRegex(MissingEvidence, "MCP transport"):
            ev.requests()
        self.assertFalse(ev.deliveries)

    def serve_robot(self, clock):
        # Only allow results after the live scheduler can commit both calls.
        log = self.root / "incoming.jsonl"
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            if log.exists() and log.read_text().count("\n") == 2:
                break
            time.sleep(0.01)
        else:
            self.fail("Missing parallel OpenCode RPCs")
        for row in map(json.loads, log.read_text().splitlines()):
            packet = SimpleNamespace(sender=row, tool="get_robot_spec", args={})
            clock.arrive(row)
            boundary = clock.plan(packet)
            while boundary.kind == "evidence" and time.monotonic() < deadline:
                time.sleep(0.01)
                boundary = clock.plan(packet)
            self.assertEqual(boundary.kind, "dispatch")
            key = clock.begin(boundary, packet)
            clock.complete(key, boundary.at)
        self.assertEqual(clock.plan().kind, "evidence")
        self.assertEqual(clock.groups[-1]["resume"], {"all": [{"result": 1}, {"result": 2}]})
        (self.root / "release").touch()

    @unittest.skipUnless(os.environ.get("SIMPLE_RUA_CLI_FIXTURES"), "requires OpenCode 2.6.3 on Linux")
    def test_real_client_parallel_rpc(self):
        requests, times = [], {}

        class Local(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(body)
                i = len(requests) - 1
                if i > 2 or self.path != "/v1/chat/completions":
                    self.send_error(400)
                    return
                if i == 0:
                    self.send_response(429)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("retry-after", "1")
                    self.end_headers()
                    self.wfile.write(b'{"error":{"message":"retry","type":"rate_limit_exceeded"}}')
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()

                def send(delta, reason=None):
                    chunk = dict(
                        id=f"chatcmpl-{i}",
                        model="vision",
                        object="chat.completion.chunk",
                        created=1,
                        choices=[dict(index=0, delta=delta, finish_reason=reason)],
                    )
                    if reason:
                        chunk["usage"] = dict(
                            prompt_tokens=21,
                            completion_tokens=8,
                            total_tokens=29,
                            prompt_tokens_details=dict(cached_tokens=3),
                            completion_tokens_details=dict(reasoning_tokens=2),
                        )
                    self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
                    self.wfile.flush()

                if i == 1:
                    for j, key in enumerate(("a", "b")):
                        fn = dict(name="robot_get_robot_spec", arguments="{}")
                        send(dict(tool_calls=[dict(type="function", id=key, index=j, function=fn)]))
                    send({}, "tool_calls")
                else:
                    send(dict(role="assistant", content="Done."))
                    send({}, "stop")
                times[i] = time.monotonic_ns()
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()
                if i == 1:
                    time.sleep(0.8)
                    times["eof"] = time.monotonic_ns()

        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), Local))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        ev = self.session(server.server_port)
        Image.new("RGB", (32, 32)).save(self.root / "obs/start.png")
        robot = dict(command=sys.executable, args=["-IB", "-c", MCP, str(self.root)], env={})
        with patch.object(ev.harness, "robot", return_value=robot):
            launch = ev.prepare(self.opening)
        launch.env.update(
            NO_PROXY="127.0.0.1,localhost", HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1"
        )
        ev.harness.check_launch(launch.argv, ev.harness.model, None)
        clock = StreamDecisions(limit_ns=20_000_000_000, evidence=ev)
        with (
            ThreadPoolExecutor(1) as pool,
            subprocess.Popen(
                launch.argv,
                env=launch.env,
                cwd=self.root / "work",
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
            ) as proc,
        ):
            service = pool.submit(self.serve_robot, clock)
            timer = threading.Timer(25, proc.kill)
            timer.start()
            try:
                result = collect(proc, ev.trace, "opencode", lambda *a, **kw: None, ev.harness, True)
                self.assertEqual(result, 0)
            finally:
                timer.cancel()
            service.result()
        retry, first, second = ev.requests(final=True)
        self.assertEqual(retry.status, "failed")
        self.assertEqual(ev.ends[retry.id].calls, ())
        self.assertGreater(first.start_ns, retry.end_ns)
        self.assertEqual(clock.groups[1]["delay_ns"], first.start_ns - retry.end_ns)
        self.assertEqual(ev.ends[first.id].calls, ("a", "b"))
        self.assertTrue(ev.ends[second.id].final)
        self.assertEqual(json.dumps(requests[0]["messages"]).count("data:image/png"), 1)
        self.assertGreaterEqual(first.end_ns, times[1])
        # Use the server's guaranteed delay even if the client already disconnected.
        self.assertLess(first.end_ns, times[1] + 800_000_000)
        self.assertEqual(len(ev.bindings), 2)
        replies = [msg for msg in requests[2]["messages"] if msg["role"] == "tool"]
        returned = {msg["tool_call_id"]: msg["content"] for msg in replies}
        for rpc, (rid, call, sent) in ev.bindings.items():
            self.assertIs(type(rpc), int)
            self.assertEqual(rid, first.id)
            self.assertEqual(returned[call], f"response-{rpc}")
            self.assertLessEqual(first.end_ns, sent)
            self.assertLessEqual(sent, ev.deliveries[rid, call])
        self.assertLess(ev.deliveries[first.id, "b"], ev.deliveries[first.id, "a"])
        self.assertLess(ev.deliveries[first.id, "a"], second.start_ns)
        stop = clock.plan()
        self.assertEqual(stop.kind, "finish")
        self.assertEqual(stop.at, clock.starts[2] + second.end_ns - ev.deliveries[first.id, "a"])
        clock.save(ev.trace, stop.at)
        self.assertEqual(json.loads((ev.trace / "target_costs.json").read_text())["online_ns"], stop.at)
        self.assertNotIn("response-", self.probe.read_text())
        audit = ev.audit()
        self.assertFalse(audit["failures"])
        self.assertEqual(len(audit["receipts"]), 2)
        self.stack.close()
        self.assertEqual(len(ev.harness.attempts), 3)
        self.assertEqual(len((ev.trace / "opencode-provider.jsonl").read_text().splitlines()), 3)
        self.assertLess(first.end_ns, times["eof"])
        usage = export_requests(ev.harness, ev.trace, ev.trace)
        self.assertEqual(usage["by_status"], {"failed": 1, "completed": 2})
        self.assertEqual(usage["completed_totals"], {"input_tokens": 42, "output_tokens": 16})
        self.assertEqual(usage["completed_totals"], usage["native_totals"])
        self.assertEqual(usage["timing_sources"], {"opencode.chat": 2})
