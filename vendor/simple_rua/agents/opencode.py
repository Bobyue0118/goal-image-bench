"""OpenCode v2 private CLI sessions with only the episode's robot MCP tools."""
import json
import os
from pathlib import Path
import sys

from .adapter import AllOf, InferenceEnd, ToolResult
from .base import Harness, Launch, ModelRequest, Opening


class OpenCode(Harness):
    name = "opencode"

    audited = adapter_v1 = True

    def dispatch_condition(self, call, history):
        # OpenCode's Chat parser releases its accepted calls together on stream termination.
        return InferenceEnd(call.request_id)

    def resume_condition(self, inference, history):
        return AllOf(*(ToolResult(c.call_id) for c in history))

    def configure_evaluation(self, launch):
        if not self.evaluation.v1:
            return launch
        if sys.platform != "linux" or self.version() != "opencode v2.6.3":
            raise ValueError("OpenCode timing requires Linux and opencode v2.6.3")
        self.attempts = []
        self.stopped = False
        plugins = self.home / ".config/opencode/plugins"
        plugins.mkdir()
        (plugins / "gib.js").write_bytes(Path(__file__).with_name("opencode_probe.js").read_bytes())
        launch.env.update(GIB_OPENCODE_MODEL=self.model,
                          GIB_OPENCODE_REQUESTS=str(self.evaluation.probe_file("opencode-requests.jsonl")),
                          GIB_OPENCODE_PROBE=str(self.evaluation.probe_file("opencode-probe.jsonl")))
        return launch

    def collect_evidence(self):
        self.evaluation.read_probe(self.evaluation.trace / "opencode-probe.jsonl")

    def provider_start(self, request_id, at_ns, body):
        # The private relay independently validates the outbound model and tool surface.
        tools = [item["function"]["name"] for item in body.get("tools", ())]
        if sorted(tools) != sorted("robot_" + tool for tool in self.evaluation.tools):
            raise ValueError("Unexpected OpenCode tool list")
        self.attempts.append((at_ns, body["model"]))

    def receipts(self, timed_out):
        ev = self.evaluation
        if not ev.v1:
            return super().receipts(timed_out)
        rows = ev.requests()
        if not rows or len(rows) != len(self.attempts):
            ev.failures.add("missing_opencode_attempt")
            return []
        if not timed_out and not (self.stopped and ev.ends.get(rows[-1].id) and ev.ends[rows[-1].id].final):
            ev.failures.add("missing_opencode_submission")
        native = list(self.model_requests(ev.trace))
        expected = [(r.id, r.start_ns, r.end_ns, r.status, self.model) for r in rows if r.end_ns is not None]
        if [(r.id, r.start_ns, r.end_ns, r.status, r.model) for r in native] != expected:
            ev.failures.add("inconsistent_opencode_receipts")
        if not timed_out:
            keys = {(rid, cid) for rid, end in ev.ends.items() for cid in end.calls}
            if (set(ev.deliveries) != keys or len(ev.bindings) != len(keys)
                    or {v[:2] for v in ev.bindings.values()} != keys):
                ev.failures.add("incomplete_opencode_tools")
        receipts = []
        for row, (sent, slug) in zip(rows, self.attempts, strict=True):
            if (slug != self.model.split("/", 1)[1] or row.start_ns > sent
                    or row.end_ns is not None and sent > row.end_ns):
                ev.failures.add("unmatched_opencode_request")
            if row.status == "completed":
                receipts.append(dict(request=row.id, model=self.model, effort=None,
                                     effort_source="invocation", tier=None, timing_source="opencode.chat"))
        return receipts

    def observe_evaluation(self, event, stamp):
        part = event.get("part", {})
        if part.get("type") == "tool" or event.get("type") == "tool_use":
            self.evaluation.check_tool(part.get("tool"), "robot_")
        if self.evaluation.v1 and event.get("type") == "step_finish" and part.get("reason") == "stop":
            self.stopped = True

    @classmethod
    def options(cls, model, effort):
        model, effort = super().options(model, effort)
        provider, _, slug = model.partition("/")
        if not provider or not slug:
            raise ValueError("OpenCode requires --model provider/model")
        return model, effort

    @staticmethod
    def evaluation_model(model):
        # Built-in provider names can override user settings and bypass the recorder.
        return "gib/" + model.split("/", 1)[1]

    @classmethod
    def command(cls, model):
        return [cls.name, "--standalone", "run", "--model", model, "--agent", "robot",
                "--title", "SimpleRUA", "--format", "json"]

    @classmethod
    def check_launch(cls, argv, model, effort):
        expected = cls.command(cls.evaluation_model(model))
        files = argv[len(expected):-2]
        if (effort or argv[:len(expected)] != expected or argv[-2:-1] != ["--"] or len(files) % 2
                or any(arg != "--file" for arg in files[::2])):
            raise ValueError("Expected the restricted OpenCode standalone robot profile")

    @classmethod
    def model_requests(cls, trace):
        if (trace / "adapter.json").exists():
            path = trace / "opencode-requests.jsonl"
            if path.exists():
                with path.open() as stream:
                    for line in stream:
                        if not line.endswith("\n"):
                            raise ValueError("Truncated OpenCode model receipt")
                        yield ModelRequest(**json.loads(line))
        elif (trace / "opencode-provider.jsonl").exists():
            from .transport import requests
            yield from requests(trace, cls.name)

    @classmethod
    def native_usage(cls, trace):
        if (trace / "adapter.json").exists():
            with (trace / cls.trace_name).open() as stream:
                for row in map(json.loads, stream):
                    event = row["event"]
                    if event["type"] == "step_finish" and "tokens" in event["part"]:
                        t = event["part"]["tokens"]
                        yield dict(input_tokens=t["input"] + t["cache"]["read"] + t["cache"]["write"],
                                   output_tokens=t["output"] + t["reasoning"])

    def provider(self):
        from .transport import relay
        provider, slug = self.model.split("/", 1)
        if self.test_url:
            if self.model != "fixture/vision":
                raise ValueError("OpenCode fixture requires --model fixture/vision")
            base, key = self.test_url + "/v1", "local-fixture"
        else:
            base = os.getenv("GIB_OPENCODE_BASE_URL")
            if not base:
                if provider != "opencode":
                    raise ValueError("Set GIB_OPENCODE_BASE_URL for this OpenCode provider")
                base = "https://opencode.ai/inference/openai/v1"
            key = os.getenv("OPENCODE_API_KEY")

        def configure(path, body):
            if path != "/chat/completions" or body["model"] != slug or not body["stream"]:
                raise ValueError("Expected streaming chat completions for the configured model")
            return {"Authorization": "Bearer " + key} if key else {}

        url, token = self.stack.enter_context(relay(self, base, configure, "Authorization"))
        model = dict(capabilities=dict(input=["text", "image"], output=["text"], tools=True))
        return {"gib": dict(package="@ai-sdk/openai-compatible",
                               settings=dict(baseURL=url, apiKey=token), models={slug: model})}

    def prepare(self, opening: Opening) -> Launch:
        env = self.environment()
        env.update(XDG_DATA_HOME=str(self.home / ".local/share"), XDG_STATE_HOME=str(self.home / ".local/state"),
                   OPENCODE_DISABLE_PROJECT_CONFIG="1", OPENCODE_DISABLE_AUTOUPDATE="1")
        robot = self.robot(opening)
        server = dict(type="local", command=[robot["command"], *robot["args"]], environment=robot["env"],
                      protocol="legacy", codemode=False)
        permissions = [dict(action="*", resource="*", effect="deny")]
        permissions.extend(dict(action=f"robot_{tool}", resource="*", effect="allow") for tool in opening.tools)
        config = dict(share="disabled", update="disable", snapshots=False, permissions=permissions,
                      media=dict(image=dict(auto_resize=False)),
                      agents=dict(robot=dict(mode="primary", description="Operate the robot")),
                      mcp=dict(servers=dict(robot=server)))
        model = self.model
        if self.test_url or getattr(self, "evaluation", None):
            model = self.evaluation_model(model)
            env.update(OPENCODE_DISABLE_MODELS_FETCH="1", OPENCODE_DISABLE_FREE_MODELS="1")
            config["providers"] = self.provider()
        path = self.home / ".config/opencode/opencode.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(config))
        argv = self.command(model)
        for image in opening.images:
            argv.extend(["--file", image])
        return Launch([*argv, "--", opening.prompt(attachments=True)], env, "attachments")

    @staticmethod
    def events(event):
        if event["type"] == "error":
            yield dict(event="agent.error", info=event)
        elif event["type"] == "text":
            yield dict(event="message", text=event["part"]["text"])
