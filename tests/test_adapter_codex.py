"""Codex 0.180.0. Opt in with SIMPLE_RUA_CLI_FIXTURES=1. Loopback Responses, no account."""

import base64
import hashlib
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
from unittest.mock import patch

from PIL import Image
from simple_rua.agents.adapter import AllOf, Immediate, ToolCallEmitted, ToolResult
from simple_rua.agents.base import Opening
from simple_rua.agents.codex import Codex
from simple_rua.agents.codex_probe import CodexProbe, select_v1
from simple_rua.agents.evaluation import Evaluation
from simple_rua.recording.decisions import MissingEvidence
from simple_rua.recording.stream import StreamDecisions
from simple_rua.runner import collect
from simple_rua.tools.bridge import Bridge

CLI = os.getenv("SIMPLE_RUA_CODEX_FIXTURE") or os.getenv("SIMPLE_RUA_CLI_FIXTURES")


class CodexV1(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        for name in ("home", "work", "obs", "trace", "tmp"):
            (self.root / name).mkdir()
        self.stack = self.enterContext(ExitStack())
        self.agent = Codex(self.root, "gpt-6.3-astra", "high", stack=self.stack)
        self.ev = Evaluation(self.agent, fast=True, adapter_v1=True)

    def test_conditions_and_identity(self):
        a, b = (ToolCallEmitted("r", str(i), "get_robot_spec", 5, i) for i in range(2))
        self.assertEqual(self.agent.dispatch_condition(a, ()), Immediate())
        self.assertEqual(self.agent.dispatch_condition(b, (a,)), ToolResult("0"))
        self.assertEqual(self.agent.resume_condition(None, (a, b)), AllOf(ToolResult("0"), ToolResult("1")))
        self.ev.observe_rpc({"callId": "0"}, 3, 6)
        self.assertEqual(self.ev.bindings[3], (None, "0", 6))
        with self.assertRaises(MissingEvidence):
            self.ev.observe_rpc({"itemId": "1"}, 4, 7)

    def test_unknown_version_and_failed_turn(self):
        with self.assertRaisesRegex(MissingEvidence, "not installed"):
            self.ev.refresh()
        with self.assertRaises(MissingEvidence):
            CodexProbe(self.ev, "codex-cli 0.179.0")
        self.agent.probe = CodexProbe(self.ev, "codex-cli 0.180.0")
        self.ev.observe({"type": "turn.failed"}, 0)
        with self.assertRaises(MissingEvidence):
            self.ev.refresh()

    def test_transport_failure_is_not_delivery(self):
        self.agent.probe = p = CodexProbe(self.ev, "codex-cli 0.180.0")
        result = dict(
            signal="mcp_result", server="robot", outcome="error", at=1, call_id="c", error="mcp_request"
        )
        self.ev.receive(dict(wall_ns=10**18, mono_ns=10**18 + p.offset, skew_ns=1, records=[result]))
        with self.assertRaises(MissingEvidence):
            self.ev.refresh()
        self.assertFalse(self.ev.deliveries)

    def test_hidden_retry_and_private_content(self):
        self.agent.probe = p = CodexProbe(self.ev, "codex-cli 0.180.0")
        attrs = [
            dict(key="event.name", value=dict(stringValue="codex.api_request")),
            dict(key="attempt", value=dict(intValue="1")),
            dict(key="prompt", value=dict(stringValue="private")),
        ]
        record = dict(observedTimeUnixNano="12", attributes=attrs)
        packet = dict(resourceLogs=[dict(scopeLogs=[dict(logRecords=[record])])])
        rows = list(select_v1(packet))
        self.assertEqual(rows, [dict(signal="hidden_retry", at=12)])
        self.ev.receive(dict(wall_ns=10**18, mono_ns=10**18 + p.offset, skew_ns=1, records=rows))
        with self.assertRaisesRegex(MissingEvidence, "retried"):
            self.ev.refresh()

    def test_emission_is_collected_once(self):
        event = dict(name="codex.tool_call_received", timeUnixNano="9", attributes=[])
        span = dict(name="tool", events=[event])
        packet = dict(resourceSpans=[dict(scopeSpans=[dict(spans=[span])])])
        self.assertEqual(list(select_v1(packet)), [])

    def test_ambiguous_prewarm_fails_before_dispatch(self):
        self.agent.probe = p = CodexProbe(self.ev, "codex-cli 0.180.0")
        p.path.write_text(
            '2026-12-29T10:03:33.125020Z INFO codex_otel.trace_safe: event.name="codex.sse_event" '
            "event.kind=response.completed input_token_count=100 output_token_count=10\n"
            '2026-12-29T10:03:33.125143Z INFO codex_otel.trace_safe: event.name="codex.startup_phase" '
            'startup.phase="startup_prewarm_after_preconnect" startup.status="completed"\n'
        )
        with self.assertRaisesRegex(MissingEvidence, "prewarm"):
            self.ev.refresh()
        self.assertFalse(self.ev.starts)

    def test_disconnect_is_distinct_from_completion_and_private(self):
        attrs = [
            dict(key="event.name", value=dict(stringValue="codex.sse_event")),
            dict(key="event.kind", value=dict(stringValue="response.completed")),
            dict(
                key="error.message", value=dict(stringValue="stream disconnected before completion: private")
            ),
        ]
        record = dict(observedTimeUnixNano="12", attributes=attrs)
        packet = dict(resourceLogs=[dict(scopeLogs=[dict(logRecords=[record])])])
        self.assertEqual(list(select_v1(packet)), [dict(signal="disconnected", at=12)])

    def test_disconnect_requires_a_separate_error_log_and_matching_retry_count(self):
        self.agent.probe = p = CodexProbe(self.ev, "codex-cli 0.180.0")
        wall = time.time_ns() // 10**9 * 10**9
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(wall // 10**9))
        info = " INFO codex_otel.trace_safe: "
        terminal = 'event.name="codex.sse_event" event.kind=response.completed '
        p.path.write_text(
            f"{stamp}.200000Z{info}{terminal}error.message=stream disconnected before completion: x\n"
        )
        start = dict(name="stream_request", trace="t", span="s", parent="p", start=wall + 100_000_000)
        receiver = dict(
            name="receiving_stream", trace="t", parent="p", start=wall + 101_000_000, end=wall + 200_000_500
        )
        self.ev.receive(dict(wall_ns=wall, mono_ns=wall + p.offset, skew_ns=0, records=[receiver, start]))
        self.ev.refresh()
        self.assertEqual(self.ev.ends["t/s"].outcome, "failed")
        self.assertEqual(self.ev.ends["t/s"].at_ns, receiver["end"] + p.offset)
        with self.assertRaisesRegex(MissingEvidence, "Uncorroborated"):
            p.verify(True)
        with self.assertRaisesRegex(MissingEvidence, "foreground turn"):
            p._line(
                f'{stamp}.300000Z{info}event.name="codex.turn_profile" sampling_request_count=2 sampling_retry_count=0'
            )

    def test_unrelated_receiving_span_cannot_end_a_retry(self):
        self.agent.probe = p = CodexProbe(self.ev, "codex-cli 0.180.0")
        wall = time.time_ns() // 10**9 * 10**9
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(wall // 10**9))
        p.path.write_text(
            f'{stamp}.200000Z INFO codex_otel.trace_safe: event.name="codex.sse_event" event.kind=response.completed '
            "error.message=stream disconnected before completion: x\n"
        )
        rows = [
            dict(name="stream_request", trace="t", span="s", parent="p", start=wall + 100_000_000),
            dict(
                name="receiving_stream",
                trace="t",
                parent="other",
                start=wall + 101_000_000,
                end=wall + 200_000_500,
            ),
        ]
        self.ev.receive(dict(wall_ns=wall, mono_ns=wall + p.offset, skew_ns=0, records=rows))
        with self.assertRaisesRegex(MissingEvidence, "Unmatched"):
            self.ev.refresh()
        self.assertFalse(self.ev.ends)

    def test_no_replay_of_tools_from_a_broken_stream(self):
        self.agent.probe = p = CodexProbe(self.ev, "codex-cli 0.180.0")
        wall = time.time_ns() // 10**9 * 10**9
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(wall // 10**9))
        p.path.write_text(
            f'{stamp}.150000Z INFO codex_otel.trace_safe: event.name="codex.tool_call_received" '
            'tool_name="get_robot_spec" tool_namespace="mcp__robot" tool_source="direct" call_id="x"\n'
            f'{stamp}.200000Z INFO codex_otel.trace_safe: event.name="codex.sse_event" event.kind=response.completed '
            "error.message=stream disconnected before completion: x\n"
        )
        self.ev.tools = ("get_robot_spec",)
        row = dict(name="stream_request", trace="t", span="s", parent="p", start=wall + 100_000_000)
        self.ev.receive(dict(wall_ns=wall, mono_ns=wall + p.offset, skew_ns=0, records=[row]))
        with self.assertRaisesRegex(MissingEvidence, "issuing a tool"):
            self.ev.refresh()

    def test_reordered_spans_and_explicit_submission(self):
        self.agent.probe = p = CodexProbe(self.ev, "codex-cli 0.180.0")
        wall = (time.time_ns() // 10**9 - 1) * 10**9
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(wall // 10**9))
        marker = ' INFO codex_otel.trace_safe: event.name="codex.sse_event" event.kind=response.completed '
        p.path.write_text(
            f"{stamp}.200000Z{marker}input_token_count=10\n"
            f"{stamp}.400000Z{marker}input_token_count=20\n"
            f'{stamp}.410000Z INFO codex_otel.trace_safe: event.name="codex.turn_profile" '
            "sampling_request_count=2 sampling_retry_count=0\n"
        )

        def feed(i):
            start = wall + 100_000_000 * (2 * i + 1)
            end = start + 100_000_500
            rows = [
                dict(name="handle_responses", usage={"output_tokens": 2}, end=end),
                dict(name="stream_request", trace="t", span=str(i), start=start),
            ]
            self.ev.receive(dict(wall_ns=wall, mono_ns=wall + p.offset, skew_ns=0, records=rows))
            self.ev.refresh()

        feed(1)
        self.assertFalse(self.ev.ends)
        feed(0)
        self.assertEqual(list(self.ev.ends), ["t/0", "t/1"])
        self.assertFalse(self.ev.ends["t/1"].final)
        self.ev.observe(dict(type="item.completed", item=dict(type="agent_message", phase="final_answer")), 0)
        self.ev.observe(dict(type="turn.completed"), 0)
        self.ev.refresh()
        self.assertTrue(self.ev.ends["t/1"].final)
        self.assertFalse(self.ev.ends["t/0"].final)

    def test_unavailable_or_incomplete_result_cannot_be_certified(self):
        self.agent.probe = p = CodexProbe(self.ev, "codex-cli 0.180.0")
        with self.assertRaises(MissingEvidence):
            p.verify(False)
        p.requests[0] = (100, "r")
        p.path.write_text("truncated")
        with self.assertRaisesRegex(MissingEvidence, "truncated"):
            p.verify(False)

    def test_no_retiming_after_clock_step(self):
        self.agent.probe = p = CodexProbe(self.ev, "codex-cli 0.180.0")
        self.ev.receive(dict(wall_ns=10**18, mono_ns=10**18 + p.offset + 10_000_000, skew_ns=0, records=[]))
        with self.assertRaises(MissingEvidence):
            self.ev.refresh()

    @unittest.skipUnless(CLI, "requires installed codex-cli 0.180.0")
    def test_two_identical_calls(self):
        self._loopback(websocket=False)

    @unittest.skipUnless(CLI, "requires installed codex-cli 0.180.0")
    def test_websocket_prewarm_and_two_identical_calls(self):
        self._loopback(websocket=True)

    @unittest.skipUnless(CLI, "requires installed codex-cli 0.180.0")
    def test_websocket_disconnect_between_two_successful_requests(self):
        self._loopback(websocket=True, disconnect=True)

    def _loopback(self, *, websocket, disconnect=False):
        ev = self.ev
        source = StreamDecisions(limit_ns=60_000_000_000, evidence=ev)
        root = self.root
        Image.new("RGB", (32, 32)).save(root / "obs/start.png")
        opening = Opening("Inspect twice.", {}, ("get_robot_spec",), {"image_path": "../obs/start.png"})
        env = dict(
            HOME=str(root / "home"),
            CODEX_HOME=str(root / "home"),
            TMPDIR=str(root / "tmp"),
            PATH=os.environ["PATH"],
            NO_PROXY="127.0.0.1,localhost",
            HTTPS_PROXY="http://127.0.0.1:1",
            HTTP_PROXY="http://127.0.0.1:1",
            OPENBLAS_NUM_THREADS="1",
        )
        with patch.dict(os.environ, env, clear=True):
            launch = self.agent.instrument(ev.prepare(opening))
        self.assertTrue(any("tool_timeout_sec=1800" in arg for arg in launch.argv))
        bodies, rpc, seals, body_end = [], [], [], []
        arrived, admitted, released = threading.Event(), threading.Event(), threading.Event()
        warmed, dropped = threading.Event(), threading.Event()

        class Local(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if websocket or self.path != "/v1/responses" or len(bodies) >= 2:
                    self.send_error(400)
                    return
                bodies.append(body)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()

                def send(typ, **data):
                    payload = json.dumps(dict(type=typ, **data))
                    self.wfile.write(f"event: {typ}\ndata: {payload}\n\n".encode())
                    self.wfile.flush()

                self.reply(len(bodies), send)

            def do_GET(self):
                # The pinned client sends masked, single-frame JSON messages.
                if not websocket or self.path != "/v1/responses":
                    self.send_error(400)
                    return
                self.connection.settimeout(5)
                key = self.headers["Sec-WebSocket-Key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
                self.protocol_version = "HTTP/1.1"
                self.send_response(101)
                self.send_header("Upgrade", "websocket")
                self.send_header("Connection", "Upgrade")
                self.send_header(
                    "Sec-WebSocket-Accept", base64.b64encode(hashlib.sha1(key.encode()).digest()).decode()
                )
                self.end_headers()
                self.close_connection = True

                def send(typ, **data):
                    payload = json.dumps(dict(type=typ, **data)).encode()
                    n = len(payload)
                    header = bytes([129, n]) if n < 126 else bytes([129, 126]) + n.to_bytes(2, "big")
                    self.wfile.write(header + payload)

                while len(bodies) < 2:
                    opcode, size = self.rfile.read(2)
                    n = size & 127
                    if n >= 126:
                        n = int.from_bytes(self.rfile.read(2 if n == 126 else 8), "big")
                    if opcode != 129 or not size & 128 or n > 1 << 20:
                        raise ValueError("Unsupported WebSocket fixture frame")
                    mask = self.rfile.read(4)
                    body = json.loads(bytes(b ^ mask[i % 4] for i, b in enumerate(self.rfile.read(n))))
                    if body["type"] != "response.create":
                        continue
                    if body.get("generate") is False:
                        warmed.set()
                        self.reply(0, send)
                    else:
                        if disconnect and len(bodies) == 1 and not dropped.is_set():
                            dropped.set()
                            return  # Close the WebSocket before any tool or usage.
                        bodies.append(body)
                        self.reply(len(bodies), send)
                self.wfile.write(bytes([136, 2, 3, 232]))

            def reply(self, i, send):
                request = f"resp_{i}"
                send("response.created", response=dict(id=request, status="in_progress"))
                if i == 0:
                    items = []
                elif i == 1:
                    items = [
                        dict(
                            type="function_call",
                            id=f"fc_{j}",
                            call_id=f"call_{j}",
                            namespace="mcp__robot",
                            name="get_robot_spec",
                            arguments="{}",
                        )
                        for j in range(2)
                    ]
                else:
                    items = [
                        dict(
                            type="message",
                            id="msg",
                            role="assistant",
                            phase="final_answer",
                            content=[dict(type="output_text", text="Done.")],
                        )
                    ]
                for j, item in enumerate(items):
                    send("response.output_item.added", output_index=j, item=item)
                    send("response.output_item.done", output_index=j, item=item)
                    if i == 1 and j == 0:
                        # WebSocket request spans can be exported only at the end of the response.
                        (arrived if websocket else admitted).wait(2)
                usage = dict(input_tokens=100, output_tokens=10, total_tokens=110)
                send(
                    "response.completed",
                    response=dict(
                        id=request,
                        object="response",
                        status="completed",
                        output=items,
                        usage=usage if i else None,
                    ),
                )
                if i == 1:
                    released.wait(2)
                    body_end.append(time.monotonic_ns())

        def log(event, **row):
            if event != "tool.begin":
                return
            packet = SimpleNamespace(sender=row, tool=row["tool"], args=row["arguments"])
            source.arrive(row)
            rpc.append(row["rpc_id"])
            arrived.set()
            deadline = time.monotonic() + 4
            while (boundary := source.plan(packet)).kind == "evidence" and time.monotonic() < deadline:
                time.sleep(0.01)
            key = source.begin(boundary, packet)
            if len(rpc) == 1:
                if not ev.ends:
                    admitted.set()
                while not ev.ends and time.monotonic() < deadline:
                    ev.refresh()
                    time.sleep(0.01)
                seals.append(next(iter(ev.ends.values())))
                released.set()
                time.sleep(0.05)  # Host-only delay. Both get_robot_spec calls cost zero.
            source.complete(key, boundary.at)

        http = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), Local))
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.shutdown)
        url = f"http://127.0.0.1:{http.server_port}/v1"
        args = [
            "-c",
            'model_provider="fixture"',
            "-c",
            "check_for_update_on_startup=false",
            "-c",
            f'model_providers.fixture={{name="Local",base_url="{url}",wire_api="responses",'
            f"supports_websockets={json.dumps(websocket)},"
            f"request_max_retries=0,stream_max_retries={int(disconnect)}}}",
        ]

        def get_robot_spec():
            if len(rpc) == 2:
                raise ValueError("Synthetic actionable rejection")
            return {}

        spec = SimpleNamespace(
            metadata={"host_timing": 2}, fps=30, tools=(), goals=(), get_robot_spec=get_robot_spec
        )
        with (
            Bridge(root, SimpleNamespace(spec=spec), log, shell=False).serve(),
            ev.probe_file("stderr.log").open("ab") as err,
            subprocess.Popen(
                [*launch.argv[:2], *args, *launch.argv[2:]],
                env=launch.env,
                cwd=root / "work",
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=err,
            ) as proc,
        ):
            timer = threading.Timer(25, proc.kill)
            timer.start()
            try:
                code = collect(proc, ev.trace, "codex", log, self.agent, True)
            finally:
                timer.cancel()
        self.stack.close()
        self.assertEqual(code, 0)
        self.assertEqual(warmed.is_set(), websocket)
        if not websocket:
            self.assertTrue(admitted.is_set())
        self.assertTrue(released.is_set())
        self.assertEqual(len(bodies), 2)
        self.assertEqual(len(set(rpc)), 2)
        report = ev.audit()
        self.assertEqual(report["service_tier"], "priority")
        self.assertFalse(report["violations"] or report["failures"])
        first, *failures, second = ev.requests(final=True)
        self.assertEqual(len(failures), int(disconnect))
        self.assertEqual(dropped.is_set(), disconnect)
        if disconnect:
            (failed,) = failures
            self.assertEqual(failed.status, "failed")
            self.assertFalse(ev.ends[failed.id].calls)
            self.assertLess(first.end_ns, failed.start_ns)
            self.assertLess(failed.start_ns, failed.end_ns)
            self.assertLess(failed.end_ns, second.start_ns)
            self.assertEqual([r["request"] for r in report["receipts"]], [first.id, second.id])
        self.assertTrue(ev.ends[second.id].final)
        self.assertEqual(seals[0].calls, ("call_0", "call_1"))
        self.assertLess(first.end_ns, body_end[0])
        self.assertEqual(
            [i["call_id"] for i in bodies[1]["input"] if i.get("type") == "function_call_output"],
            ["call_0", "call_1"],
        )
        self.assertIn("Synthetic actionable rejection", json.dumps(bodies[1]["input"]))
        a, b = ev.calls[first.id].values()
        self.assertLess(a.at_ns, ev.ingress[rpc[0]])
        self.assertLess(b.at_ns, first.end_ns)
        self.assertLess(first.end_ns, ev.deliveries[first.id, a.call_id])
        self.assertLess(ev.deliveries[first.id, a.call_id], ev.ingress[rpc[1]])
        self.assertLess(ev.deliveries[first.id, b.call_id], second.start_ns)
        self.assertLess(ev.ingress[rpc[0]], b.at_ns)
        end = source.plan()
        self.assertEqual(end.kind, "finish")
        if disconnect:
            self.assertEqual(source.groups[2]["delay_ns"], second.start_ns - failed.end_ns)
        source.save(ev.trace, end.at)  # Also require exact frozen replay.
        lag = ev.ingress[rpc[1]] - ev.deliveries[first.id, a.call_id]
        self.assertEqual(source.starts[1], ev.ingress[rpc[0]] - first.start_ns)
        self.assertEqual(source.starts[2], b.at_ns - first.start_ns + lag)
        expected = max(first.end_ns - first.start_ns, source.starts[2])
        self.assertEqual(end.at, expected + second.end_ns - ev.deliveries[first.id, b.call_id])
