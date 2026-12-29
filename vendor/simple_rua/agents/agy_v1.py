"""Antigravity API and subscription modes, embedded server, one foreground conversation.

The CLI consumes the entire HTTP body, then runs tools serially. Neither the
stream-json step timestamps nor their durations define request boundaries.
PreToolUse and PostToolUse expose the CLI's call ID and step index. The same
step is present in the MCP progress token alongside a separate RPC ID.
"""
from collections import deque
from dataclasses import replace
import json
import re

from simple_rua.recording.decisions import MissingEvidence
from .adapter import InferenceEnded, InferenceStarted, ToolCallEmitted, all_results, serial_after_end
from .evidence import appended, calibrate
from .gemini import completion, model_slug


class GeminiAdapter:
    adapter_v1 = True

    dispatch_condition = staticmethod(serial_after_end)
    resume_condition = staticmethod(all_results)

    @property
    def probe(self):
        return self.evaluation.probe_source(self.evaluation.trace / "agy-hooks.jsonl")

    def prepare_adapter(self, login):
        self.evaluation.probe_file("agy-hooks.jsonl")
        self.provider_identity = None
        self.offset = 0
        self.session = self.channel = self.inference = self.last_end = None
        self.pending = deque()
        self.pre = self.rpc = None
        self.last_step = -1
        self.initialized = False
        self.login = login
        self.verified_version = self.version()
        if login:
            if self.verified_version != "1.6.5" or model_slug(self.model) != "gemini-4-neon-high":
                raise RuntimeError("AGY_USE_LOGIN requires agy 1.6.5 and Gemini 4 Neon High")
            self.skew, self.clock_offset = min(calibrate() for _ in range(8))
            self.origin = None
            self.planner_step = -1
            return
        if self.verified_version not in ("1.6.1", "1.6.5"):
            raise RuntimeError("Antigravity Adapter v1 requires agy 1.6.1 or 1.6.5 with the Gemini API")

    def _require(self, valid, reason):
        if not valid:
            self.evaluation.fail(reason)
            raise MissingEvidence(reason)

    def provider_start(self, request_id, at_ns, body):
        ev = self.evaluation
        with ev.lock:
            self.collect_evidence()
            self._require(not self.inference and not self.pending,
                          "Overlapping Antigravity requests or unavailable tool results")
            self._require(not self.last_end or self.last_end.calls or self.last_end.outcome == "failed",
                          "Unexpected inference after final Gemini text")
            self.inference = request_id
            self.stream = bytearray()
            ev.emit(InferenceStarted(request_id, at_ns))

    def provider_chunk(self, request_id, at_ns, data):
        self._require(request_id == self.inference, "Unknown Gemini stream")
        self.stream.extend(data)

    def provider_end(self, request_id, at_ns, status):
        ev = self.evaluation
        with ev.lock:
            self._require(request_id == self.inference, "Unknown Gemini response")
            self.inference = None
            if status != 200:
                self.last_end = InferenceEnded(request_id, at_ns, (), outcome="failed")
                ev.emit(self.last_end)
                return
            response_id, calls, usage = completion(self.stream, self.model)
            self.stream.clear()
            self._seal(request_id, at_ns, response_id, calls)
            return usage

    def _seal(self, request_id, at_ns, response_id, calls):
        ev = self.evaluation
        self.native_ids = set()
        keys = []
        for index, (native_id, name) in enumerate(calls):
            ev.check_tool(name, "mcp_robot_")
            tool = name.removeprefix("mcp_robot_")
            self._require(name == "mcp_robot_" + tool and tool in ev.tools, "Unsupported Gemini tool")
            # If the API omits functionCall.id the CLI generates its own UUID later.
            key = native_id if native_id is not None else f"{response_id}/{index}"
            call = ToolCallEmitted(request_id, key, tool, at_ns, index, upper_bound=True)
            self.pending.append((call, native_id))
            ev.emit(call)
            keys.append(key)
        self.last_end = InferenceEnded(request_id, at_ns, tuple(keys))
        ev.emit(self.last_end)

    def _subscription_steps(self, before=None):
        from .agy_steps import planner_steps
        ev = self.evaluation
        skew, offset = calibrate()
        self._require(2 * abs(offset - self.clock_offset) <= skew + self.skew + 2,
                      "Antigravity wall/monotonic clock mapping changed")
        for idx, a, b, calls in planner_steps(self.home, self.session, self.planner_step, ev.tools):
            if before is not None and idx >= before:
                break
            start, end = a + self.clock_offset, b + self.clock_offset
            self._require(not self.pending and self.origin is not None and self.origin <= start <= end,
                          "Missing invocation or overlapping Antigravity planner steps")
            rid = f"{self.session}/{idx}"
            # A failed attempt may leave only a zero-length error step. Include
            # the first invocation's entire wait. Later retries stay in the gap.
            first = self.origin if self.planner_step < 0 else start
            ev.emit(InferenceStarted(rid, first))
            self._seal(rid, end, rid, [c for c in calls if c[1] != "read_file"])
            self.planner_step = idx
            with (ev.trace / "agy-steps.jsonl").open("a") as log:
                print(json.dumps(dict(id=rid, model=self.model, status="completed", start_ns=first,
                                      end_ns=end, points={"planner_start": start},
                                      timing_source="agy.subscription.steps")), file=log)

    def _conversation(self, sid):
        self._require(isinstance(sid, str) and sid and sid == (self.session or sid),
                      "Invalid or independent Antigravity source")
        self.session = sid

    def _hook(self, row):
        self._conversation(row["session"])
        self._require(row["model"] == model_slug(self.model), "Antigravity hook model mismatch")
        if self.login:
            if row["phase"] == "PreInvocation":
                if self.origin is None:
                    self.origin = row["at_ns"]
                return
            if row["name"] == "read_file":
                if row["phase"] == "PreToolUse" and row["decision"] == "deny":
                    return  # No read started. Keep the denied request on the client clock.
                self._require(row["decision"] in ("auto_approve", "allow"), "Unapproved Antigravity image")
                self.evaluation.native("read_file", row["step"], row["phase"] == "PreToolUse", row["at_ns"])
                return
            if not self.pending:
                self._subscription_steps(row["step"])
        self._require(row["decision"] == "allow", "Antigravity hook rejected tool")
        self._require(self.pending, "Unclaimed Antigravity tool")
        call, provider_id = self.pending[0]
        native_id = row["call_id"]
        self._require(isinstance(native_id, str) and native_id and type(row["step"]) is int
                      and row["name"] == "mcp_robot_" + call.tool
                      and (provider_id is None or provider_id == native_id),
                      "Antigravity tool differs from the sealed response")
        if row["phase"] == "PreToolUse":
            # Only tool steps are causal. Other UI steps can be inserted or omitted.
            self._require(self.pre is None and row["step"] > self.last_step and call.at_ns <= row["at_ns"],
                          "Reordered Antigravity tool")
            self._require(native_id not in self.native_ids, "Repeated Antigravity call identity")
            self.native_ids.add(native_id)
            self.last_step = row["step"]
            self.pre = row
            return
        self._require(row["phase"] == "PostToolUse" and self.rpc is not None
                      and row["step"] == self.last_step and self.pre["call_id"] == native_id and self.rpc <= row["at_ns"]
                      and not row["transport_error"], "Missing or broken Antigravity tool result")
        self.evaluation.delivered(call.call_id, row["at_ns"], request_id=call.request_id)
        self.pending.popleft()
        self.pre = self.rpc = None

    def collect_evidence(self):
        # Hooks close the append-only record before returning to the CLI.
        for pos, line in appended(self.probe, self.offset):
            if not line.endswith(b"\n"):
                break
            self._hook(json.loads(line))
            self.offset = pos

    def observe_rpc(self, meta, rpc_id, at_ns):
        self.collect_evidence()
        self._conversation(meta.get("antigravity.google/conversation_id"))
        self._conversation(meta.get("antigravity.google/root_conversation_id"))
        token = re.fullmatch(r"([^:]+):(\d+)", meta.get("progressToken", ""))
        self._require(token and self.pre and self.rpc is None and self.pre["at_ns"] <= at_ns
                      and int(token[2]) == self.pre["step"] and token[1] == (self.channel or token[1]),
                      "Unidentified or reordered Antigravity MCP request")
        self.channel, self.rpc = token[1], at_ns
        call, _ = self.pending[0]
        self.evaluation.bind(call.call_id, rpc_id, at_ns, request_id=call.request_id)

    def observe_native(self, event):
        ev = self.evaluation
        with ev.lock:
            if event["event"] == "init":
                self._conversation(event["conversation_id"])
                self._require(not self.initialized and event["init"]["model"] == self.model,
                              "Antigravity init model mismatch")
                self.initialized = True
            elif event["event"] == "step_update":
                self._conversation(event["step_update"]["conversation_id"])
            elif self.submitted(event):
                result = event["result"]
                self._conversation(result["conversation_id"])
                self.collect_evidence()
                if self.login:
                    self._subscription_steps()
                self._require(self.initialized and not self.inference and self.last_end
                              and not self.last_end.calls and self.last_end.outcome == "completed"
                              and not self.last_end.final and result.get("response", "").strip()
                              and not result.get("error") and result.get("finished_reason") in (None, "stop")
                              and self.offset == self.probe.stat().st_size
                              and result.get("num_turns") == 1 and not self.pending,
                              "Incomplete Antigravity submission or conflicting native evidence")
                self.last_end = replace(self.last_end, final=True)
                ev.emit(self.last_end)

    def receipts(self, timed_out):
        ev = self.evaluation
        if (not self.initialized or not self.last_end or not (self.login or self.provider_identity)
                or self.offset != self.probe.stat().st_size
                or (not timed_out and (not self.last_end.final or self.pending or self.inference))):
            ev.failures.add("incomplete_telemetry")
        if self.login:
            return [dict(request=r.id, model=self.model, version_cli=self.verified_version, effort=None,
                         effort_source="model", tier=None, timing_source="agy.subscription.steps")
                    for r in ev.requests() if r.status == "completed"]
        model, level = self.provider_identity or (None, None)
        return [dict(request=r.id, model=r.model, provider_model=model, thinking_level=level,
                     version_cli=self.verified_version, effort=None, effort_source="invocation",
                     tier=None, timing_source=r.timing_source) for r in ev.requests() if r.status == "completed"]
