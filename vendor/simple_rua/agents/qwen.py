"""Qwen Code headless, single-source Chat Completions and serial, non-read-only MCP."""

import json
import os
from urllib.parse import urlsplit

from .adapter import AllOf, InferenceEnd, ToolResult
from .base import Harness, Launch, ModelRequest, Opening, stream_json_events, stream_json_submitted
from .node_probe import node_probe

_VERSION = "0.34.0"
_FILES = {
    "cli-entry.js": "720ea0d9e4672ec45f4031dbd692efb9ce829bc74f244bb8ec77be514b0c0bf0",
    "cli.js": "b12e675a7317a25b52fa112c8eef1e55759ca9c3a34d4edce4ee8d698f230c13",
    "chunks/chunk-2UOMCYQG.js": "deeecf7685053e231565ca69eaa5d1cc3c1fc4d95a9764cb21953a4a2626f2e3",
    "chunks/chunk-7AT5QTVN.js": "d2433a987986d1f08f467484f2c976572d6a6fed83375ca2446f4d99dd3f1d18",
    "chunks/chunk-PEMXLWZK.js": "6afa433dbad88b8b19406eed2766556848e36a1d2d6a4f8d09d202c9e7003eac",
    "chunks/chunk-ZGDLFBEM.js": "0bfcc08487560fcdcf26cdd264edcf9f17bb94d9db6943aa980e4f956c3b5fab",
}
_TOOL_FLAGS = [
    "--core-tools", "none", "--exclude-tools", "edit", "get_goal", "notebook_edit", "read_file",
    "run_shell_command", "update_goal", "--allowed-tools", "mcp__robot", "--output-format", "stream-json",
]


class Qwen(Harness):
    name = "qwen"
    session_env = ("DASHSCOPE_API_KEY", "QWEN_BASE_URL")
    events = staticmethod(stream_json_events)
    submitted = staticmethod(stream_json_submitted)
    audited = adapter_v1 = True

    def prepare(self, opening: Opening) -> Launch:
        env = self.environment()
        test_url = self.test_url
        env["OPENAI_API_KEY"] = "local-fixture" if test_url else os.environ["DASHSCOPE_API_KEY"]
        url = test_url + "/v1" if test_url else os.environ["QWEN_BASE_URL"]
        argv = ["qwen", "--bare", "--auth-type", "openai", "--openai-base-url", url, "--model", self.model,
                "--mcp-config", self.mcp_config(opening), *_TOOL_FLAGS, "--prompt", opening.prompt()]
        return Launch(argv, env, "robot_paths")

    def configure_evaluation(self, launch):
        ev = self.evaluation
        if not ev.v1:
            raise ValueError("Qwen Code requires Harness Adapter v1 for formal evaluation")
        url = launch.argv[5].rstrip("/")
        endpoint = urlsplit(url)
        if not self.test_url and (endpoint.scheme != "https" or endpoint.netloc not in {
            "dashscope.aliyuncs.com", "dashscope-intl.aliyuncs.com", "dashscope-us.aliyuncs.com",
            "coding.dashscope.aliyuncs.com", "coding-intl.dashscope.aliyuncs.com",
        } or endpoint.query or endpoint.fragment):
            raise ValueError("Expected an official DashScope HTTPS endpoint")
        self.session_id = None
        self.final_seen = False
        self.submitted = self.valid_submission
        launch.env.update(GIB_QWEN_MODEL=self.model,
                          GIB_QWEN_ENDPOINT=url + "/chat/completions", GIB_QWEN_TOOLS=json.dumps(ev.tools),
                          QWEN_CODE_NO_UPDATE_NOTIFIER="1")
        return node_probe(self, launch, package="@qwen-code/qwen-code", version=_VERSION, files=_FILES)

    @classmethod
    def check_launch(cls, argv, model, effort):
        super().check_launch(argv, model, effort)
        if (argv[:5] != ["qwen", "--bare", "--auth-type", "openai", "--openai-base-url"]
                or argv[6:9] != ["--model", model, "--mcp-config"] or argv[10:-1] != [*_TOOL_FLAGS, "--prompt"]
                or set(json.loads(argv[9])["mcpServers"]) != {"robot"} or effort is not None):
            raise ValueError("Unexpected Qwen Code invocation")

    def dispatch_condition(self, call, history):
        end = InferenceEnd(call.request_id)
        return AllOf(end, ToolResult(history[-1].call_id)) if history else end

    def resume_condition(self, inference, history):
        return AllOf(*(ToolResult(c.call_id) for c in history))

    def collect_evidence(self):
        self.evaluation.read_probe(self.evaluation.trace / "qwen-probe.jsonl")

    @staticmethod
    def valid_submission(event):
        return (stream_json_submitted(event) and event.get("terminal_reason") == "completed"
                and event.get("is_error") is False and event.get("permission_denials") == []
                and isinstance(event.get("result"), str) and bool(event["result"].strip()))

    def observe_evaluation(self, event, stamp):
        ev = self.evaluation
        kind = event.get("type")
        if event.get("parent_tool_use_id") or self.final_seen:
            ev.fail("Unexpected Qwen execution source or post-submission output")
        if kind in ("assistant", "user", "result") and (
                not self.session_id or event.get("session_id") != self.session_id):
            ev.fail("Unexpected Qwen session")
        if kind == "system" and event.get("subtype") == "init":
            expected = {"mcp__robot__" + tool for tool in ev.tools}
            if (self.session_id or not event.get("session_id") or event.get("model") != self.model
                    or event.get("qwen_code_version") != _VERSION
                    or event.get("mcp_servers") != [{"name": "robot", "status": "connected"}]
                    or sorted(event["tools"]) != sorted(expected)):
                ev.fail("Unverified Qwen model, version or robot MCP permissions")
            self.session_id = event.get("session_id")
        elif kind == "assistant":
            for part in event["message"]["content"]:
                if part["type"] == "tool_use":
                    ev.check_tool(part.get("name"), "mcp__robot__")
        elif kind == "result":
            self.final_seen = self.valid_submission(event)
            if not self.final_seen:
                ev.fail("No verified Qwen submission")

    @classmethod
    def model_requests(cls, trace):
        path = trace / "qwen-requests.jsonl"
        if path.exists():
            with path.open() as stream:
                for row in map(json.loads, stream):
                    row.pop("tier", None)
                    yield ModelRequest(**row)

    @classmethod
    def native_usage(cls, trace):
        with (trace / cls.trace_name).open() as stream:
            for item in map(json.loads, stream):
                event = item["event"]
                if event.get("type") == "result" and "usage" in event:
                    yield event["usage"]

    def receipts(self, timed_out):
        ev = self.evaluation
        path = ev.trace / "qwen-requests.jsonl"
        if not path.is_file() or not self.session_id:
            ev.failures.add("missing_qwen_session")
            return []
        attempts = ev.requests()
        if not timed_out:
            if (not attempts or not self.final_seen or not ev.ends.get(attempts[-1].id)
                    or not ev.ends[attempts[-1].id].final or len(ev.ends) != len(attempts)):
                ev.failures.add("missing_qwen_submission")
            calls = {(e.request_id, c) for e in ev.ends.values() for c in e.calls}
            if (calls != set(ev.deliveries) or len(calls) != len(ev.bindings)
                    or calls != {t[:2] for t in ev.bindings.values()}):
                ev.failures.add("missing_qwen_rpc")
        raw = path.read_text()
        rows = [json.loads(line) for line in raw.splitlines()]
        expected = [(r.id, r.start_ns, r.end_ns, r.status) for r in attempts if r.end_ns is not None]
        if (not raw.endswith("\n") or any(r["model"] != self.model for r in rows)
                or [(r["id"], r["start_ns"], r["end_ns"], r["status"]) for r in rows] != expected):
            ev.failures.add("invalid_qwen_receipts")
        return [dict(request=r["id"], model=r["model"], effort=None, effort_source="invocation",
                     tier=r.get("tier"), timing_source=r["timing_source"]) for r in rows if r["status"] == "completed"]
