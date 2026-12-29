"""Kimi Code 2.11.1, one foreground print prompt and the official Kimi API."""
import json
import os
from decimal import Decimal
from pathlib import Path

from .adapter import AllOf, InferenceEnd, ToolResult
from .base import Harness, Launch, ModelRequest, Opening
from .node_probe import node_probe

_VERSION = "2.11.1"
_PREFIX = "mcp__robot__"


def _arguments(raw):
    # A delta contains the original JSON. The started event serializes the parsed object again.
    def number(token):
        value = Decimal(token)
        if not value.is_finite():
            raise ValueError("Invalid Kimi numeric argument")
        # Keep 1.0 equal to 1 without conflating either with true or losing decimal precision.
        return (value,)

    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("Ambiguous Kimi tool arguments")
        return obj

    return json.loads(raw, object_pairs_hook=unique, parse_int=number, parse_float=number, parse_constant=number)


class Kimi(Harness):
    name = "kimi"
    session_env = ("MOONSHOT_API_KEY",)
    audited = adapter_v1 = True

    def dispatch_condition(self, call, history):
        end = InferenceEnd(call.request_id)
        return AllOf(end, ToolResult(history[-1].call_id)) if history else end

    def resume_condition(self, inference, history):
        return AllOf(*(ToolResult(call.call_id) for call in history))

    def prepare(self, opening: Opening):
        if hasattr(self, "evaluation") and not self.evaluation.v1:
            raise ValueError("Kimi Code requires Harness Adapter v1")
        env = self.environment()
        home = self.home / ".kimi-code"
        home.mkdir()
        endpoint = (self.test_url or "https://api.moonshot.ai") + "/v1"
        model = json.dumps(self.model)
        (home / "config.toml").write_text(
            f'default_model = {model}\n[providers.robot]\ntype = "kimi"\nbase_url = "{endpoint}"\n'
            f'api_key_env = "MOONSHOT_API_KEY"\n[models.{model}]\nprovider = "robot"\n'
            f'model = {model}\nmax_context_size = 262144\n'
            'capabilities = ["image_in", "thinking", "tool_use"]\n'
        )
        server = dict(self.robot(opening), deferred=False)
        (home / "mcp.json").write_text(json.dumps(dict(mcpServers=dict(robot=server))))
        tools = [_PREFIX + tool for tool in opening.tools]
        agent = self.home / "robot.md"
        agent.write_text("---\nname: robot\ndescription: Robot operator\ntools: " + json.dumps(tools)
                         + "\nsubagents: []\n---\nOnly use the provided robot tools.\n")
        images = [(self.out / "work" / path).resolve(strict=True) for path in opening.images]
        if any(p.parent != (self.out / "obs").resolve() or p.suffix != ".png" for p in images):
            raise ValueError("Kimi requires registered observation PNGs")
        env.update(KIMI_CODE_HOME=str(home), KIMI_CODE_WATCH="false", KIMI_CODE_NO_UPDATE_CHECK="1",
                   DO_NOT_TRACK="1", MOONSHOT_API_KEY="fixture" if self.test_url else os.environ["MOONSHOT_API_KEY"],
                   GIB_KIMI_IMAGES=json.dumps(list(map(str, images))), GIB_KIMI_MODEL=self.model,
                   GIB_KIMI_ENDPOINT=endpoint, GIB_KIMI_TOOLS=json.dumps(tools))
        argv = ["kimi", "--model", self.model, "--agent-file", str(agent), "-p", opening.prompt(attachments=True),
                "--output-format", "stream-json"]
        self._version_seen = False
        self._calls, self._results, self._pending = [], [], {}
        return node_probe(self, Launch(argv, env, "attachments"), package="@moonshot-ai/kimi-code", version=_VERSION,
                          files={"dist/main.mjs": "bbb02168aadb468d9021451514de22f756431fc29dbc7de024ce88b4679d4f16"})

    @classmethod
    def check_launch(cls, argv, model, effort):
        if (len(argv) != 9 or argv[:4] != ["kimi", "--model", model, "--agent-file"] or
                Path(argv[4]).name != "robot.md" or argv[5] != "-p" or
                argv[7:] != ["--output-format", "stream-json"] or effort is not None):
            raise ValueError("Unexpected Kimi Code launch")

    @staticmethod
    def events(event):
        if event.get("type") == "error":
            yield dict(event="agent.error", info=event)
        elif event.get("role") == "assistant" and event.get("content"):
            yield dict(event="message", text=event["content"])

    def observe_evaluation(self, event, stamp):
        if event.get("type") == "system.version":
            if event.get("version") != _VERSION:
                self.evaluation.fail("Unsupported Kimi Code CLI version")
            self._version_seen = True
        for call in event.get("tool_calls", ()):
            cid, fn = call["id"], call["function"]
            self.evaluation.check_tool(fn["name"], _PREFIX)
            # PromptJsonWriter flushes all streamed deltas at the first result.
            # A later tool.call.started can then report the same pending call once.
            if cid in self._pending:
                previous = self._pending[cid]
                if (previous is None or previous[2] == len(self._results)
                        or previous[0] != fn["name"]
                        or _arguments(previous[1]) != _arguments(fn["arguments"])):
                    self.evaluation.fail("Conflicting Kimi tool notification")
                self._pending[cid] = None
            else:
                self._pending[cid] = (fn["name"], fn["arguments"], len(self._results))
                self._calls.append((cid, fn["name"]))
        if event.get("role") == "tool":
            cid = event["tool_call_id"]
            if cid not in self._pending or cid != next(iter(self._pending)):
                self.evaluation.fail("Unexpected Kimi tool result")
                return
            del self._pending[cid]
            self._results.append(cid)

    def collect_evidence(self):
        self.evaluation.read_probe(self.out / "trace/kimi-probe.jsonl")

    @classmethod
    def _rows(cls, trace):
        path = trace / "kimi-requests.jsonl"
        if path.is_file():
            with path.open() as stream:
                for line in stream:
                    if not line.endswith("\n"):
                        raise ValueError("Truncated Kimi provider receipt")
                    yield json.loads(line)

    @classmethod
    def model_requests(cls, trace):
        for row in cls._rows(trace):
            row.pop("native_usage", None)
            yield ModelRequest(**row)

    @classmethod
    def native_usage(cls, trace):
        for row in cls._rows(trace):
            if row["status"] == "completed":
                yield row["native_usage"]

    def receipts(self, timed_out):
        ev = self.evaluation
        attempts = ev.requests()
        if not timed_out:
            if (not attempts or len(attempts) != len(ev.ends) or not ev.ends.get(attempts[-1].id)
                    or not ev.ends[attempts[-1].id].final):
                ev.failures.add("missing_kimi_submission")
            keys = [(r.id, c) for r in attempts if r.id in ev.ends for c in ev.ends[r.id].calls]
            calls = [(c.call_id, _PREFIX + c.tool) for r in attempts
                     for _, c in sorted(ev.calls.get(r.id, {}).items())]
            if (self._pending or self._calls != calls or self._results != [c for _, c in keys]
                    or set(ev.deliveries) != set(keys) or len(ev.bindings) != len(keys)
                    or {v[:2] for v in ev.bindings.values()} != set(keys)):
                ev.failures.add("incomplete_kimi_tools")
        rows = list(self.model_requests(ev.trace))
        expected = [(r.id, r.start_ns, r.end_ns, r.status) for r in attempts if r.end_ns is not None]
        if (not self._version_seen or not rows or any(r.model != self.model for r in rows)
                or [(r.id, r.start_ns, r.end_ns, r.status) for r in rows] != expected):
            ev.failures.add("incomplete_kimi_evidence")
        return [dict(request=r.id, model=r.model, effort=None, effort_source="invocation",
                     tier=None, timing_source=r.timing_source)
                for r in rows if r.status == "completed"]
