"""Single-foreground DSH headless with the native DeepSeek Messages provider."""
import json
import os
from pathlib import Path

from simple_rua.system import host
from .adapter import AllOf, InferenceEnd, ToolResult
from .base import ROBOT_TIMEOUT_S, Harness, Launch, ModelRequest, Opening
from .node_probe import node_probe


VERSION = "0.3.0-rc.3"
FILES = {
    "lib/bin.js": "d35e3bd512c438ff509e4b0d0a39fc63d07076d340ea9d6a2a848c3a7c7e74ce",
    "../dsh-agent-loop/lib/index.js": "0fd3fdba8bc06c1b88e364495b93ee19809f6ea55eb9d00ab52268b2dc3c14d0",
    "../dsh-llm-deepseek/lib/index.js": "01957ea15b98476d67b8c4e1f8bd1c48682ffdb6bc184e4afe42289a120a8782",
    "../dsh-mcp-client/lib/index.js": "2b75e7f32dd32674cc634eaadd62d51a2686c38eafc5cf9504089472cb39cd5b",
    "../dsh-tools/lib/shared-DQyaYz78.js": "163e5775bcdec353b2a5065e8adcb2f2fdcc24cb9b1c65c852693f2c73fe77a8",
    "../dsh-headless/lib/json-stream-Dc3g2Bl1.js": "b3855e7169b03abf0d747dc672c7ee6a39be4cb019ddb2ba51433a308c093db1",
    "../../@modelcontextprotocol/client/dist/stdio.mjs": "26bba09797abb03929888ce234141ab89e5456a8ff3cdf5fadcb522d42f4ba3e",
}


def _usage(tokens):
    fields = {"inputTokens": "input_tokens", "outputTokens": "output_tokens",
              "cacheReadTokens": "cached_input_tokens", "cacheWriteTokens": "cache_creation_input_tokens"}
    return {out: tokens[key] for key, out in fields.items() if key in tokens}


class DeepSeek(Harness):
    name = "dsh"
    session_env = ("DEEPSEEK_API_KEY",)
    audited = adapter_v1 = True
    efforts = ("off", "low", "high", "max")

    @staticmethod
    def dispatch_condition(call, history):
        # DSH orders the batch after stream completion. MCP tools are exclusive.
        end = InferenceEnd(call.request_id)
        return AllOf(end, ToolResult(history[-1].call_id)) if history else end

    @staticmethod
    def resume_condition(inference, history):
        return AllOf(*(ToolResult(c.call_id) for c in history))

    def prepare(self, opening: Opening) -> Launch:
        env = self.environment()
        test_url = self.test_url
        patch = self.home / "robot.patch.yml"
        v1 = getattr(getattr(self, "evaluation", None), "v1", False)
        profile = dsh_profile(self.robot(opening), self.model, test_url, v1=v1, effort=self.effort)
        patch.write_text(json.dumps(profile))
        env["DSH_HOME"] = str(self.home/".dsh")
        # DSH syncs every ancestor of DSH_HOME, including read-only mount points.
        unsupported = [str(p) for p in self.home.parents if not host.supports_directory_sync(p)]
        if unsupported:
            env["SIMPLE_RUA_UNSYNCABLE_DIRS"] = json.dumps(unsupported)
            env["NODE_OPTIONS"] = "--import=" + Path(__file__).with_name("dsh_nfs.mjs").as_uri()
        if test_url and not v1:
            env["FIXTURE_KEY"] = "local-fixture"
        else:
            env["DEEPSEEK_API_KEY"] = "local-fixture" if test_url else os.environ["DEEPSEEK_API_KEY"]
        argv = ["dsh", "headless", "--patch", str(patch), "--json", "--approval-policy", "never", opening.prompt()]
        return Launch(argv, env, "robot_paths")

    def configure_evaluation(self, launch):
        if not self.evaluation.v1:
            raise ValueError("Audited DSH requires Harness Adapter v1")
        # Keep pre-v1 sessions and archived traces on their original exit semantics.
        self.submitted = self._submitted_v1
        self.session_id = self.turn_end = self.final = None
        self.unavailable = None
        launch.env.update(GIB_DSH_MODEL=self.model, GIB_DSH_EFFORT=self.effort or "high",
                          GIB_DSH_ROOT=self.test_url or "https://api.deepseek.com/anthropic",
                          GIB_DSH_TOOLS=json.dumps(self.evaluation.tools))
        return node_probe(self, launch, package="@deepseek-ai/dsh", version=VERSION, files=FILES)

    @classmethod
    def check_launch(cls, argv, model, effort):
        # Model and effort come from the patch. Check their actual wire values in receipts().
        if (len(argv) != 8 or argv[:3] != ["dsh", "headless", "--patch"]
                or Path(argv[3]).name != "robot.patch.yml" or argv[4:7] != ["--json", "--approval-policy", "never"]):
            raise ValueError("Expected the restricted DSH headless profile")

    def collect_evidence(self):
        self.evaluation.read_probe(self.evaluation.trace / "dsh-probe.jsonl")

    @staticmethod
    def _submitted_v1(event):
        return event.get("type") == "final" and event.get("reason") == {"kind": "completed"}

    def observe_evaluation(self, event, stamp):
        ev = self.evaluation
        kind = event["type"]
        if self.final is not None:
            ev.fail("Unexpected DSH output after submission")
        if kind == "session":
            if self.session_id or not event.get("sessionId"):
                ev.fail("Invalid DSH session")
            self.session_id = event["sessionId"]
        elif kind == "tool_call":
            key, tool = event["callId"], event["tool"]
            if self.unavailable is not None or not key:
                ev.fail("Unmatched DSH tool request")
            if not tool.startswith("mcp__robot__") or tool.removeprefix("mcp__robot__") not in ev.tools:
                # A proposed name can be rejected locally. No robot action or
                # waiting interval exists, so this time stays on the agent clock.
                self.unavailable = key, tool
        elif kind == "tool_result" and self.unavailable is not None:
            key, tool = self.unavailable
            self.unavailable = None
            if (event.get("callId") != key or event.get("status") != "error"
                    or (event.get("error") or {}).get("code") != "UNKNOWN_TOOL"):
                ev.violations.add(tool)
        elif kind == "status" and event["phase"] == "turn_end":
            self.turn_end = event["reason"]
        elif kind == "final":
            if (not self.session_id or event.get("sessionId") != self.session_id
                    or event.get("reason") != self.turn_end):
                ev.fail("Inconsistent DSH final record")
            self.final = self._submitted_v1(event)

    @classmethod
    def model_requests(cls, trace):
        path = trace / "dsh-requests.jsonl"
        if path.is_file():
            with path.open() as src:
                for row in map(json.loads, src):
                    row.pop("effective_effort")
                    row.pop("response_model", None)
                    row.pop("tier", None)
                    row["usage"] = _usage(row["usage"])
                    yield ModelRequest(**row)

    @classmethod
    def native_usage(cls, trace):
        with (trace / cls.trace_name).open() as src:
            for row in map(json.loads, src):
                event = row["event"]
                # Headless omits the whole step total after a retry without usage.
                if event.get("phase") == "step_end":
                    yield _usage(event.get("usage", {}))

    def receipts(self, timed_out):
        ev = self.evaluation
        if self.unavailable is not None:
            ev.failures.add("unconfirmed_dsh_rejection")
        attempts = ev.requests()
        if not timed_out:
            if (not self.final or not attempts or len(ev.ends) != len(attempts)
                    or not ev.ends.get(attempts[-1].id) or not ev.ends[attempts[-1].id].final):
                ev.failures.add("missing_dsh_submission")
            keys = {(r.id, c) for r in attempts if r.id in ev.ends for c in ev.ends[r.id].calls}
            if (ev.deliveries.keys() != keys or len(ev.bindings) != len(keys)
                    or {v[:2] for v in ev.bindings.values()} != keys):
                ev.failures.add("incomplete_dsh_tools")
        path = ev.trace / "dsh-requests.jsonl"
        if not path.is_file():
            ev.failures.add("missing_dsh_receipts")
            return []
        raw = path.read_text()
        rows = [json.loads(line) for line in raw.splitlines()]
        expected = [(r.id, r.start_ns, r.end_ns, r.status) for r in attempts if r.end_ns is not None]
        if not rows or not raw.endswith("\n") or [
            (r["id"], r["start_ns"], r["end_ns"], r["status"]) for r in rows
        ] != expected:
            ev.failures.add("dsh_attempt_mismatch")
        result = []
        for row in rows:
            if (row["model"] != self.model or row["effective_effort"] != (self.effort or "high")
                    or row["status"] == "completed" and row.get("response_model") != self.model):
                ev.failures.add("unexpected_model_or_effort")
            if row.get("tier") not in (None, "standard"):
                ev.failures.add("unexpected_dsh_tier")
            result.append(dict(request=row["id"], model=row["model"], effort=self.effort, status=row["status"],
                               effective_effort=row["effective_effort"], effort_source="provider.request",
                               response_model=row.get("response_model"), tier=row.get("tier"),
                               timing_source="dsh.messages"))
        return result

    @staticmethod
    def events(event):
        if event["type"] == "text":
            yield dict(event="message", text=event["text"])
        elif event["type"] in ("error", "turn.failed") or event.get("is_error"):
            yield dict(event="agent.error", info=event)

    @staticmethod
    def shutdown_warning(first, info, code):
        sid = first.get("sessionId")
        return (first.get("type") == "session" and sid and code == 0
                and info == {"type": "error", "message": f'session "{sid}": flush on a closed handle'})


def dsh_profile(robot, model, test_url=None, *, v1=False, effort=None):
    disabled = """tool-bash tool-pwsh tool-jobs tool-fs tool-fs-search tool-skill upstream-skills
        agent-instructions tool-agent-team tool-subagent-control tool-subagent tool-subagent-fork
        tool-workflow tool-web tool-todo tool-goal web-search-deepseek web-deepseek-api
        web-fetch-http mcp-resources session-title-llm""".split()
    plugins = [dict(id="mcp-robot", name="@deepseek-ai/dsh-mcp-client",
                    config=dict(**robot, serverName="robot", transport="stdio",
                                toolCallTimeoutMs=ROBOT_TIMEOUT_S * 1000))]
    patches = []
    provider = "deepseek-official"
    if v1:
        # Exercise the same Messages parser and MCP path in the offline fixture.
        disabled.append("session-log-deepseek")
        patches.append(dict(id="agent-loop", config=dict(maxParallelToolCalls=1)))
        if test_url:
            patches.append(dict(id="llm-deepseek", config=dict(baseURL=test_url)))
    elif test_url:
        provider = "pilot-fixture"
        route = dict(api="openai-completions", apiKeyEnv="FIXTURE_KEY", baseURL=test_url+"/v1",
                     models=[dict(id=model, name=model, input=["text", "image"], contextWindow=200000)])
        patches.append(dict(id="llm-pi-ai",
                            config=dict(providers={provider:route})))
    selection = dict(provider=provider, model=model)
    if effort:
        selection["reasoningEffort"] = effort
    return patches + [dict(id=name, disabled=True) for name in disabled] + [
        dict(id="agent-default-model", config=selection),
        dict(insert=plugins)]
