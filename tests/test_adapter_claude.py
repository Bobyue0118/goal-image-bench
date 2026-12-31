"""Claude Code 2.1.358, local Messages stream and stdio MCP only."""

import io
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
from simple_rua.agents.adapter import AllOf, Immediate, InferenceStarted, ToolResult
from simple_rua.agents.base import Opening
from simple_rua.agents.claude import Claude
from simple_rua.agents.claude_relay import Transcript, forward
from simple_rua.agents.evaluation import Evaluation
from simple_rua.recording.decisions import MissingEvidence
from simple_rua.recording.stream import StreamDecisions
from simple_rua.runner import collect
from simple_rua.tools.bridge import Bridge

from gib.agents import OPUS

TOOL = "get_robot_spec"
IDS = ("toolu_a", "toolu_b")


def messages(i):
    usage = dict(input_tokens=100, output_tokens=1, cache_creation_input_tokens=0, cache_read_input_tokens=0)
    yield dict(
        type="message_start",
        message=dict(
            id=f"msg_{i}",
            model=OPUS,
            content=[],
            usage=usage,
            type="message",
            role="assistant",
            stop_reason=None,
        ),
    )
    for index, cid in enumerate(IDS if i == 1 else (None,)):
        block = dict(type="text", text="")
        delta = dict(type="text_delta", text="Done")
        if cid:
            block = dict(type="tool_use", id=cid, name="mcp__robot__" + TOOL, input={})
            # Claude Max may send an empty fragment for tools without arguments.
            delta = dict(type="input_json_delta", partial_json="{}" if index else "")
        yield dict(type="content_block_start", index=index, content_block=block)
        yield dict(type="content_block_delta", index=index, delta=delta)
        yield dict(type="content_block_stop", index=index)
    yield dict(
        type="message_delta",
        delta=dict(stop_reason="tool_use" if i == 1 else "end_turn"),
        usage=dict(output_tokens=10),
    )
    yield dict(type="message_stop")


def sse(data):
    return b"event: " + data["type"].encode() + b"\r\ndata: " + json.dumps(data).encode() + b"\r\n\r\n"


class ClaudeAdapter(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for d in ("trace", "work", "obs", "tmp"):
            (self.root / d).mkdir()
        self.stack = self.enterContext(ExitStack())
        self.agent = Claude(self.root, OPUS, "high", stack=self.stack)
        self.ev = Evaluation(self.agent, adapter_v1=True)
        self.ev.tools = (TOOL,)
        self.trace = self.agent.transcript = Transcript(self.agent)
        self.request = dict(
            model=OPUS,
            stream=True,
            output_config=dict(effort="high"),
            tools=[dict(name="mcp__robot__" + TOOL)],
        )

    def test_missing_or_partial_tool_input_never_releases_a_call(self):
        events = list(messages(1))
        for i in (2, 3):
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                forward(
                    io.BytesIO(b"".join(map(sse, events[:i]))),
                    io.BytesIO(),
                    Transcript(self.agent).begin(self.request),
                )
        self.assertFalse(self.ev.calls)

    def test_local_cli_rejections_must_be_confirmed_and_never_dispatch(self):
        events = list(messages(1))
        events[1]["content_block"]["name"] = "mcp__robot__missing"
        events[5]["delta"]["partial_json"] = '{"bad":'
        stream = self.trace.begin(self.request)
        self.ev.emit(InferenceStarted(stream.id, time.monotonic_ns()))
        forward(io.BytesIO(b"".join(map(sse, events))), io.BytesIO(), stream)
        self.assertFalse(self.ev.calls)
        self.assertEqual(self.ev.ends[stream.id].calls, ())
        self.assertEqual(self.trace.stop_reason, "tool_use")
        self.trace.observe(dict(type="assistant", message=dict(
            id="msg_1", content=[events[i]["content_block"] for i in (1, 4)])), 0)
        for cid, cause in zip(IDS, (dict(call_ended="target_unavailable"), dict(input_invalid=True))):
            row = dict(type="user", tool_result_meta=[dict(id=cid, **cause)],
                       message=dict(content=[dict(type="tool_result", tool_use_id=cid, is_error=True)]))
            for wrong in (dict(id=cid), dict(id=cid, mcp_error_source="downstream_unreachable", **cause)):
                with self.assertRaisesRegex(ValueError, "Unconfirmed"):
                    self.trace.observe(dict(row, tool_result_meta=[wrong]), 1)
            self.trace.observe(row, 1)
        self.assertEqual(self.trace.delivered, set(IDS))
        self.assertFalse(self.ev.deliveries)
        self.ev.observe_rpc({self.agent.mcp_id_key: IDS[0]}, 1, time.monotonic_ns())
        with self.assertRaisesRegex(MissingEvidence, "reached MCP"):
            self.ev.refresh()

    def test_native_normalization_and_duplicate_ids(self):
        events = list(messages(1))
        events[2]["delta"]["partial_json"] = "[]"
        events[4]["content_block"]["id"] = IDS[0]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            forward(io.BytesIO(b"".join(map(sse, events))), io.BytesIO(), self.trace.begin(self.request))
        self.assertEqual(self.ev.calls["claude-1"][0].call_id, IDS[0])

    def test_malformed_sse_redacts_payload(self):
        stream = self.trace.begin(self.request)
        with self.assertRaisesRegex(ValueError, r"SSE data \(JSONDecodeError, length=6, offset=0\)") as error:
            forward(io.BytesIO(b"data: secret\n\n"), io.BytesIO(), stream)
        self.assertNotIn("secret", str(error.exception))
        self.assertFalse(self.ev.calls)

    def test_stream_closes_before_results_and_requires_native_receipts(self):
        stream = self.trace.begin(self.request)
        self.ev.emit(InferenceStarted(stream.id, time.monotonic_ns()))
        data = b"".join(map(sse, messages(1)))
        sink = io.BytesIO()
        forward(io.BytesIO(data), sink, stream)
        self.assertEqual(sink.getvalue(), data)
        end = self.ev.ends[stream.id]
        self.assertEqual(end.calls, IDS)
        self.assertFalse(end.final)
        a, b = self.ev.calls[stream.id].values()
        self.assertEqual(self.agent.dispatch_condition(a, ()), Immediate())
        self.assertEqual(self.agent.dispatch_condition(b, (a,)), ToolResult(a.call_id))
        self.assertEqual(self.agent.resume_condition(end, (a, b)), AllOf(*(ToolResult(c) for c in IDS)))
        # Echoing both IDs in a subsequent prompt cannot replace native delivery.
        batch = dict(role="user", content=[dict(type="tool_result", tool_use_id=cid) for cid in IDS])
        follow = self.trace.begin(dict(self.request, messages=[batch]))
        self.ev.emit(InferenceStarted(follow.id, time.monotonic_ns()))
        forward(io.BytesIO(b"".join(map(sse, messages(2)))), io.BytesIO(), follow)
        self.trace.initialized = True
        with self.assertRaisesRegex(ValueError, "submission"):
            self.trace.observe(dict(type="result", subtype="success", stop_reason="end_turn",
                                    terminal_reason="completed"), time.monotonic_ns())
        self.assertFalse(self.ev.ends[follow.id].final)

    def test_prompt_format_is_not_a_clock(self):
        self.trace.stop_reason = "tool_use"
        reminder = dict(role="system", content=[dict(type="text", text="Reminder")])
        self.trace.begin(dict(self.request, messages=[reminder]))
        self.trace.stop_reason = "end_turn"
        with self.assertRaisesRegex(ValueError, "after end_turn"):
            self.trace.begin(self.request)

    def test_unsupported_version_and_crash_cannot_submit(self):
        self.ev.observe(dict(type="system", subtype="init", claude_code_version="unknown"), 0)
        with self.assertRaises(MissingEvidence):
            self.ev.refresh()
        with self.assertRaisesRegex(ValueError, "submission"):
            self.trace.observe(dict(type="result", subtype="success", is_error=False), 1)

    def test_heartbeat_does_not_release_a_pending_tool(self):
        cid, name = IDS[0], "mcp__robot__" + TOOL
        self.trace.calls[cid] = ("claude-1", "msg_1", name)
        self.trace.seen.add(cid)
        heartbeat = dict(type="tool_progress", parent_tool_use_id=cid, tool_name=name, heartbeat=True)
        for at in (30, 60, 90):
            self.trace.observe(heartbeat, at * 10**9)
        self.assertFalse(self.ev.deliveries)
        self.assertFalse(self.trace.delivered)
        for change in (
            dict(agent_id="child"),
            dict(parent_tool_use_id=IDS[1]),
            dict(tool_name="Read"),
            dict(heartbeat=False),
            dict(type="assistant"),
        ):
            with self.assertRaisesRegex(ValueError, "secondary source"):
                self.trace.observe(heartbeat | change, 100 * 10**9)
        self.trace.delivered.add(cid)
        with self.assertRaisesRegex(ValueError, "secondary source"):
            self.trace.observe(heartbeat, 120 * 10**9)

    def test_missing_client_receipt(self):
        self.trace.seen.add(IDS[0])
        with self.assertRaisesRegex(ValueError, "transport"):
            self.trace.observe(
                dict(
                    type="user",
                    message=dict(content=[dict(type="tool_result", tool_use_id=IDS[0], is_error=True)]),
                    tool_result_meta=[dict(id=IDS[0], mcp_error_source="downstream_unreachable")],
                ),
                1,
            )
        self.assertFalse(self.ev.deliveries)

    def result_clock(self):
        # Put the recorded timestamp one second after boot, even on freshly booted hosts.
        offset = 1_000_000_000 - 1_798_543_834_197_000_000
        self.enterContext(patch("simple_rua.agents.claude_relay.calibrate", return_value=(1, offset)))
        self.trace = self.agent.transcript = Transcript(self.agent)
        return 1_000_000_000

    def test_delayed_image_output_keeps_the_native_result_timestamp(self):
        source = self.result_clock()
        cid = IDS[0]
        self.trace.calls[cid] = ("claude-1", "msg_1", "mcp__robot__" + TOOL)
        self.trace.seen.add(cid)
        event = dict(
            type="user",
            timestamp="2026-12-29T11:30:34.197Z",
            message=dict(content=[dict(type="tool_result", tool_use_id=cid)]),
            tool_result_meta=[dict(id=cid)],
        )
        # A later RPC can arrive before stdout has drained the preceding image.
        self.ev.bind(cid, 6, source - 3_000_000)
        self.ev.returned[6] = source - 2_000_000
        self.ev.bind(IDS[1], 7, source + 5_000_000)
        self.trace.observe(event, source + 5_265_436)
        self.assertEqual(self.ev.deliveries["claude-1", cid], source)

    def test_invalid_native_result_clock_fails_closed(self):
        source = self.result_clock()
        for bad in (None, "", "11:30:34.197Z", "2026-12-29T11:30:34.197+01:00"):
            with self.assertRaisesRegex(ValueError, "timestamp"):
                self.trace._result_time(IDS[0], bad, 1)
        stamp = "2026-12-29T11:30:34.197Z"
        with self.assertRaisesRegex(ValueError, "unique"):
            self.trace._result_time(IDS[0], stamp, source)
        self.ev.bind(IDS[0], 6, source - 3_000_000)
        self.ev.returned[6] = source - 2_000_000
        with self.assertRaisesRegex(ValueError, "outside RPC interval"):
            self.trace._result_time(IDS[0], stamp, source - 1)
        self.ev.returned[6] = source + 999_999
        self.assertEqual(self.trace._result_time(IDS[0], stamp, source + 10**7), source + 999_999)
        self.ev.returned[6] = source + 1_000_000
        with self.assertRaisesRegex(ValueError, "outside RPC interval"):
            self.trace._result_time(IDS[0], stamp, source + 10**7)
        with patch("simple_rua.agents.claude_relay.calibrate", return_value=(1, self.trace.offset + 10**7)):
            with self.assertRaisesRegex(ValueError, "clock mapping"):
                self.trace._result_time(IDS[0], stamp, 1)
        self.assertFalse(self.ev.deliveries)

    def test_unregistered_tool_and_effort_change(self):
        with self.assertRaisesRegex(ValueError, "tool surface"):
            self.trace.begin(dict(self.request, tools=[dict(name="Read")]))
        with self.assertRaisesRegex(ValueError, "effort"):
            self.trace.begin(dict(self.request, output_config=dict(effort="low")))

    def test_parallel_configuration_is_not_the_serial_policy(self):
        (self.root / "trace/robot_tools.json").write_text(
            json.dumps([dict(name=TOOL, annotations=dict(readOnlyHint=True))])
        )
        with self.assertRaisesRegex(ValueError, "serial policy"):
            self.agent.instrument(SimpleNamespace())

    def test_unconfirmed_final_and_bad_stop(self):
        stream = self.trace.begin(self.request)
        self.ev.emit(InferenceStarted(stream.id, time.monotonic_ns()))
        events = list(messages(2))
        events[-2]["delta"]["stop_reason"] = "max_tokens"
        with self.assertRaisesRegex(ValueError, "unsupported"):
            forward(io.BytesIO(b"".join(map(sse, events))), io.BytesIO(), stream)
        self.assertFalse(self.ev.ends)

    def test_each_request_owns_its_upstream_connection(self):
        from http.client import HTTPConnection
        from urllib.parse import urlsplit

        from simple_rua.agents.claude_relay import messages as relay

        connections = []

        class Local(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                connections.append(self.connection)
                data = b"".join(map(sse, messages(len(connections))))
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), Local))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.agent.test_url = f"http://127.0.0.1:{server.server_port}"
        launch = SimpleNamespace(argv=["claude", "--session-id", "private"])
        headers = {"User-Agent": "claude-cli/2.1.358 fixture", "X-Claude-Code-Session-Id": "private"}
        with relay(self.agent, launch) as url:
            target = urlsplit(url)
            for _ in range(2):
                client = HTTPConnection(target.hostname, target.port, timeout=3)
                self.addCleanup(client.close)
                client.request("POST", target.path + "/v1/messages", json.dumps(self.request), headers)
                with client.getresponse() as response:
                    self.assertEqual(response.status, 200)
                    response.read()
        self.assertEqual(len(connections), 2)
        self.assertIsNot(connections[0], connections[1])
        self.assertEqual(len(self.ev.ends), 2)
        self.assertFalse(self.ev.failures)

    def test_unrelated_provider_never_receives_credentials(self):
        from http.client import HTTPConnection
        from urllib.parse import urlsplit

        from simple_rua.agents.claude_relay import messages as relay

        launch = SimpleNamespace(argv=["claude", "--session-id", "private"])
        with relay(self.agent, launch) as url:
            target = urlsplit(url)
            with patch("http.client.HTTPSConnection.request") as send:
                for path in ("/v1/messages", target.path + "/v1/messages"):
                    conn = HTTPConnection(target.hostname, target.port, timeout=3)
                    self.addCleanup(conn.close)
                    conn.request("POST", path, b"{}")
                    self.assertEqual(conn.getresponse().status, 403)
                send.assert_not_called()

    @unittest.skipUnless(os.getenv("SIMPLE_RUA_CLI_FIXTURES"), "opt in to installed Claude CLI and loopback")
    def test_native_serial_mcp_and_body_end(self):
        source = StreamDecisions(limit_ns=60_000_000_000, evidence=self.ev)
        first = threading.Event()
        seen = []
        ends = []

        class Local(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                i = len(seen) - 1
                if i == 0:
                    self.send_response(429)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("request-id", "req_failed")
                    self.send_header("Retry-After", "1")
                    self.end_headers()
                    self.wfile.write(
                        b'{"type":"error","error":{"type":"rate_limit_error","message":"retry"}}'
                    )
                    return
                if i > 2:
                    self.send_error(400)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("request-id", f"req_{i}")
                self.end_headers()
                for obj in messages(i):
                    self.wfile.write(sse(obj))
                    if i == 1 and obj["type"] == "content_block_stop" and not obj["index"]:
                        # The first command must get through before the response finishes.
                        if not first.wait(5):
                            return
                time.sleep(0.15)
                ends.append(time.monotonic_ns())

        def log(event, **row):
            if event == "tool.begin":
                packet = SimpleNamespace(sender=row, tool=row["tool"], args=row["arguments"])
                source.arrive(row)
                boundary = source.plan(packet)
                key = source.begin(boundary, packet)
                if not first.is_set():
                    first.set()
                    time.sleep(0.4)
                source.complete(key, boundary.at)

        server = self.stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Local))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.stack.callback(server.shutdown)
        Image.new("RGB", (32, 32)).save(self.root / "obs/start.png")
        opening = Opening("Two calls", {}, (TOOL,), dict(image_path="../obs/start.png"))
        with patch.dict(os.environ, dict(HOME=str(self.root), PATH=os.environ["PATH"]), clear=True):
            self.agent.test_url = f"http://127.0.0.1:{server.server_port}"
            launch = self.agent.instrument(self.ev.prepare(opening))
        launch.env.update(
            NO_PROXY="127.0.0.1,localhost", HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1"
        )
        self.assertEqual(launch.env["ANTHROPIC_API_KEY"], "local-fixture")
        self.assertNotIn("--include-partial-messages", launch.argv)
        self.assertNotIn("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", launch.env)
        self.assertTrue(launch.env["ANTHROPIC_BASE_URL"].startswith("http://127.0.0.1:"))
        trace = self.root / "trace"
        spec = SimpleNamespace(fps=30, metadata={"host_timing": 2}, tools=(), goals=(), get_robot_spec=dict)
        with (
            Bridge(self.root, SimpleNamespace(spec=spec), log, shell=True).serve(),
            launch.stdin.open("rb") as stdin,
            subprocess.Popen(
                launch.argv, env=launch.env, cwd=self.root / "work", stdin=stdin, stdout=subprocess.PIPE
            ) as proc,
        ):
            timer = threading.Timer(20, proc.kill)
            timer.start()
            try:
                self.assertEqual(collect(proc, trace, "claude", log, self.agent, True), 0)
            finally:
                timer.cancel()
        self.ev.refresh(final=True)
        self.assertEqual(len(seen), 3)
        retry, a, b = self.ev.requests(final=True)
        self.assertEqual(retry.status, "failed")
        self.assertLess(retry.end_ns, a.start_ns)
        self.assertTrue(self.ev.ends[b.id].final)
        self.assertEqual(self.ev.ends[a.id].calls, IDS)
        self.assertLessEqual(ends[0], a.end_ns)
        self.assertLessEqual(ends[1], b.end_ns)
        self.assertEqual([x[1] for x in self.ev.bindings.values()], list(IDS))
        first_sent, second_sent = (x[2] for x in self.ev.bindings.values())
        self.assertLess(first_sent, self.ev.calls[a.id][1].at_ns)
        self.assertLess(a.end_ns, self.ev.deliveries[a.id, IDS[0]])
        self.assertLess(self.ev.deliveries[a.id, IDS[0]], second_sent)
        self.assertLess(self.ev.deliveries[a.id, IDS[1]], b.start_ns)
        end = source.plan()
        self.assertEqual(end.kind, "finish")
        source.save(trace, end.at)
        audit = self.ev.audit()
        self.assertFalse(audit["failures"])
        self.assertEqual([r["status"] for r in audit["receipts"]], ["failed", "completed", "completed"])
        records = list(self.agent.model_requests(trace))
        self.assertEqual([r.end_ns for r in records], [retry.end_ns, a.end_ns, b.end_ns])
        self.assertEqual([r.usage["output_tokens"] for r in records[1:]], [10, 10])
        self.assertFalse((trace / "claude-timing.jsonl").exists())
