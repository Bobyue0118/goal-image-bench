"""Kimi Code 2.11.1, one foreground print prompt and the official Kimi API."""
import json
import os
from decimal import Decimal
from pathlib import Path

from .adapter import all_results, serial_after_end
from .base import Launch, ModelRequest, Opening, ProbedHarness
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


class Kimi(ProbedHarness):
    name = "kimi"
    session_env = ("MOONSHOT_API_KEY",)
    audited = adapter_v1 = True

    dispatch_condition = staticmethod(serial_after_end)
    resume_condition = staticmethod(all_results)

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

    @classmethod
    def model_requests(cls, trace):
        for row in cls._rows(trace):
            row.pop("native_usage", None)
            yield ModelRequest(**row)

    @classmethod
    def native_usage(cls, trace):
        for row in cls._rows(trace):
            if row["status"] == "completed":
                yield row.get("native_usage", {})

    def receipts(self, timed_out):
        ev = self.evaluation
        attempts, rows = self.checked_probe(timed_out)
        if not timed_out:
            calls = [(c.call_id, _PREFIX + c.tool) for r in attempts
                     for _, c in sorted(ev.calls.get(r.id, {}).items())]
            if self._pending or self._calls != calls or self._results != [cid for cid, _ in calls]:
                ev.failures.add("incomplete_kimi_tools")
        if not self._version_seen:
            ev.failures.add("missing_kimi_version")
        return [dict(request=r["id"], model=r["model"], effort=None, effort_source="invocation",
                     tier=None, timing_source=r["timing_source"]) for r in rows if r["status"] == "completed"]
