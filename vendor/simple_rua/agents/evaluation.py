"""Per-session permissions and online evidence for an audited evaluation."""
from dataclasses import replace
import json
import subprocess
import threading
import time

from simple_rua.recording.decisions import MissingEvidence
from .codex_timing import reconstruct


def _direct_mcp(launch, harness, fast):
    """The bundled Astra profile forces a JS executor even with code_mode disabled.

    Keep the selected model's settings and instructions. Only narrow the tool
    surface, in a session-local catalog. Never change the user's configuration.
    """
    raw = subprocess.check_output(["codex", "debug", "models", "--bundled"], env=launch.env,
                                  cwd=harness.out / "work", timeout=30)
    model, = (m for m in json.loads(raw)["models"] if m["slug"] == harness.model)
    for k in ("tool_mode", "multi_agent_version", "apply_patch_tool_type"):
        model.pop(k, None)
    model.update(experimental_supported_tools=[], supports_search_tool=False)
    catalog = harness.out / "trace/codex-tools.json"
    catalog.write_text(json.dumps(dict(models=[model])))
    args = ["-c", f"model_catalog_json={json.dumps(str(catalog))}"]
    for name in ("code_mode", "code_mode_only", "multi_agent_v2", "browser_use", "computer_use"):
        args.extend(["--disable", name])
    if fast:
        args.extend(["-c", 'service_tier="fast"'])
    return replace(launch, argv=[*launch.argv[:2], *args, *launch.argv[2:]])


class Evaluation:
    """Collect native CLI evidence; never advance target time from an OTLP receipt."""

    def __init__(self, harness, *, fast=False):
        if harness.name not in ("codex", "claude", "agy", "opencode"):
            raise ValueError("No audited tool policy for this harness")
        if fast and harness.name != "codex":
            raise ValueError("Fast service tier requires Codex")
        self.harness = harness
        harness.evaluation = self
        self.fast = fast
        self.trace = harness.out / "trace"
        self.tools = ()
        self.allowed = ()
        self.active, self.native = {}, []
        self.violations, self.failures = set(), set()
        self.condition = threading.Condition()
        self.batches, self.requests_cache = [], None

    def prepare(self, opening):
        launch = self.harness.prepare(replace(opening, prefer_single=False))
        self.tools = opening.tools
        # No native command interpreter, including for trivial shell commands.
        # AGY account login needs a path-checked PNG reader. Claude and
        # OpenCode use only the opening attachments and explicit MCP server.
        if self.harness.name == "codex":
            launch = _direct_mcp(launch, self.harness, self.fast)
            self.allowed = ("list_mcp_resources", "list_mcp_resource_templates")
        elif self.harness.name == "agy" and launch.image_delivery == "read_file":
            self.allowed = ("read_file",)
        return launch

    def receive(self, batch):
        with self.condition:
            self.batches.append(batch)
            self.requests_cache = None
            self.condition.notify_all()

    def observe(self, event, stamp):
        """Native stdout timestamps come from the runner, independent of bridge IDs."""
        name = self.harness.name
        kind = event.get("type")
        if kind in ("turn.failed", "error") or event.get("is_error") or event.get("event") == "error":
            self.failures.add("harness_error")
        if name == "codex" and kind in ("item.started", "item.completed"):
            item = event["item"]
            typ, tool = item.get("type"), item.get("tool")
            # The CLI labels its own resource-list functions as MCP calls to
            # the "codex" server. These are timed local tools, not robot calls.
            if typ == "mcp_tool_call" and item.get("server") == "codex":
                self._native(tool, item["id"], kind == "item.started", stamp)
            elif typ == "mcp_tool_call":
                if item.get("server") != "robot" or tool not in self.tools:
                    self.violations.add(f"{item.get('server')}/{tool}")
            elif typ == "tool_call":
                self._native(tool, item["id"], kind == "item.started", stamp)
            elif typ in ("command_execution", "file_change", "web_search", "collab_tool_call",
                         "image_generation") or tool:
                self.violations.add(str(tool or typ))
        elif name == "claude" and kind == "assistant":
            for block in event["message"]["content"]:
                if block["type"] in ("tool_use", "server_tool_use"):
                    self._check(block.get("name"), "mcp__robot__")
        elif name == "opencode":
            part = event.get("part", {})
            if part.get("type") == "tool" or kind == "tool_use":
                self._check(part.get("tool"), "robot_")
        elif name == "agy":
            step = event.get("step_update", {})
            if step.get("step_type") == "tool":
                tool = step.get("tool_name")
                if tool == "read_file":
                    if step["state"] in ("ACTIVE", "DONE"):
                        self._native(tool, step["step_index"], step["state"] == "ACTIVE", stamp)
                else:
                    self._check(tool, "mcp_robot_")

    def _check(self, tool, prefix):
        if not tool or not tool.startswith(prefix) or tool[len(prefix):] not in self.tools:
            self.violations.add(str(tool))

    def _native(self, tool, key, start, stamp):
        if tool not in self.allowed:
            self.violations.add(str(tool))
        elif start:
            self.active.setdefault(key, stamp)
        elif key in self.active:
            self.native.append((self.active.pop(key), stamp))
        else:
            self.failures.add("native_start_missing")

    def native_intervals(self):
        merged = []
        for a, b in sorted(self.native):
            if merged and a <= merged[-1][1]:
                a, prev = merged.pop()
                b = max(prev, b)
            merged.append((a, b))
        return tuple(merged)

    def requests(self, *, through_ns=None, final=False, timeout=5):
        """Poll without blocking, but require response boundaries before scheduling a tool."""
        if self.harness.name != "codex":
            if through_ns is None and not final:
                return ()
            rows = tuple(self.harness.model_requests(self.trace))
            if not rows or any(r.start_ns is None or r.end_ns is None for r in rows):
                raise MissingEvidence(f"{self.harness.name} has no complete request telemetry")
            return rows
        deadline = time.monotonic() + timeout
        with self.condition:
            while True:
                if self.requests_cache is None:
                    self.requests_cache = tuple(reconstruct(self.batches, live=True))
                rows = self.requests_cache
                if through_ns is None and not final:
                    return rows
                if rows and all(r.end_ns is not None for r in rows):
                    if final:
                        return rows
                    # Dispatch and response.completed arrive on separate queues.
                    # Keep the original send time for tools emitted mid-stream.
                    # An observed sampling_end can rule out an earlier request,
                    # but waiting for it could block on the tool itself.
                    latest = rows[-1]
                    if (latest.status == "completed" and latest.start_ns <= through_ns
                            and latest.points.get("sampling_end", through_ns) >= through_ns):
                        return rows
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise MissingEvidence("Incomplete Codex dispatch or response telemetry")
                self.condition.wait(remaining)

    def audit(self, *, timed_out=False):
        """Post-run audit after the CLI and OTLP receiver have drained."""
        if self.active:
            self.failures.add("native_end_missing")
        permissions = self.trace / "permissions.jsonl"
        if self.harness.name == "agy" and permissions.exists():
            for line in permissions.read_text().splitlines():
                rule = json.loads(line)
                if rule["decision"] == "deny":
                    self.violations.add(rule["name"])
        stamps = [r for batch in self.batches for r in batch["records"] if "signal" in r]
        for r in stamps:
            if r["signal"] in ("failed", "incomplete", "http_error"):
                self.failures.add(r["signal"])
        receipts = [r for r in stamps if r["signal"] == "completed" and "tier" in r]
        tiers = sorted({r["tier"] for r in receipts if r["tier"]})
        if self.harness.name == "codex":
            requests = self.requests()
            if not requests or (not timed_out and any(r.end_ns is None for r in requests)):
                self.failures.add("incomplete_telemetry")
            if self.fast:
                if len(receipts) != sum(r.status == "completed" for r in requests):
                    self.failures.add("missing_service_tier_receipt")
                for r in receipts:
                    if r["tier"] not in ("priority", "fast"):
                        self.failures.add("unexpected_service_tier")
                    if r["effort"] != self.harness.effort or r["model"] != self.harness.model:
                        self.failures.add("unexpected_model_or_effort")
        result = dict(harness=self.harness.name, portal=sorted(self.tools), native=list(self.allowed),
                      native_intervals=self.native_intervals(), violations=sorted(self.violations),
                      failures=sorted(self.failures), requested_tier="fast" if self.fast else None,
                      service_tier=tiers[0] if len(tiers) == 1 else None, receipts=receipts)
        (self.trace / "permissions.json").write_text(json.dumps(result, indent=2))
        return result
