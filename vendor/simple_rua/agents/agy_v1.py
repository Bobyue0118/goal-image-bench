"""Antigravity 1.6.1 and 1.6.5 / Gemini API, embedded server, one foreground conversation.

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
from .adapter import AllOf, InferenceEnd, InferenceEnded, InferenceStarted, ToolCallEmitted, ToolResult
from .gemini import completion, model_slug


class GeminiAdapter:
    adapter_v1 = True

    @staticmethod
    def dispatch_condition(call, history):
        end = InferenceEnd(call.request_id)
        return AllOf(end, ToolResult(history[-1].call_id)) if history else end

    @staticmethod
    def resume_condition(inference, history):
        return AllOf(*(ToolResult(c.call_id) for c in history))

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
        self.steps = [("user_input", None)]
        self.native = {}
        self.results = []
        self.initialized = False
        if login:
            raise RuntimeError("AGY_USE_LOGIN lacks per-attempt start and stream evidence for Adapter v1")
        self.verified_version = self.version()
        if self.verified_version not in ("1.6.1", "1.6.5"):
            raise RuntimeError("Antigravity Adapter v1 requires agy 1.6.1 or 1.6.5 with the Gemini API")

    def _require(self, valid, reason):
        if not valid:
            self.evaluation.fail(reason)
            raise MissingEvidence(reason)

    def provider_start(self, request_id, at_ns, body):
        ev = self.evaluation
        with ev.condition:
            self.collect_evidence()
            self._require(not self.inference and not self.pending and not self.pre,
                          "Overlapping Antigravity requests or unavailable tool results")
            # A different model source must not be mistaken for a continuation.
            answers = [(part["functionResponse"].get("id"), part["functionResponse"].get("name"))
                       for item in body["contents"] for part in item["parts"] if "functionResponse" in part]
            self._require(answers == self.results, "Gemini tool response history mismatch")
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
        with ev.condition:
            self._require(request_id == self.inference, "Unknown Gemini response")
            self.inference = None
            if status != 200:
                # agy allocates a native error_message step before retrying. Its
                # zero duration is not an attempt clock. Check it at submission.
                self.steps.append(("error_message", None))
                self.last_end = InferenceEnded(request_id, at_ns, (), outcome="failed")
                ev.emit(self.last_end)
                return
            response_id, calls, usage = completion(self.stream, self.model)
            self.stream.clear()
            self.steps.append(("agent_response", usage))
            self.native_ids = set()
            keys = []
            for index, (native_id, name) in enumerate(calls):
                ev.check_tool(name, "mcp_robot_")
                tool = name.removeprefix("mcp_robot_")
                self._require(name == "mcp_robot_" + tool and tool in ev.tools, "Unsupported Gemini tool")
                # Without a functionCall.id the CLI generates a UUID later. Preserve
                # the provider's response/part identity and capture that UUID separately.
                key = native_id if native_id is not None else f"{response_id}/{index}"
                call = ToolCallEmitted(request_id, key, tool, at_ns, index, upper_bound=True)
                self.pending.append((len(self.steps), call, native_id))
                self.steps.append(("tool", name))
                ev.emit(call)
                keys.append(key)
            self.last_end = InferenceEnded(request_id, at_ns, tuple(keys))
            ev.emit(self.last_end)
            return usage

    def _conversation(self, sid):
        self._require(isinstance(sid, str) and sid and sid == (self.session or sid),
                      "Invalid or independent Antigravity source")
        self.session = sid

    def _hook(self, row):
        self._conversation(row["session"])
        self._require(row["model"] == model_slug(self.model) and row["decision"] == "allow",
                      "Antigravity hook rejected tool or model")
        self._require(self.pending, "Unclaimed Antigravity tool")
        index, call, provider_id = self.pending[0]
        native_id = row["call_id"]
        self._require(isinstance(native_id, str) and native_id and row["step"] == index
                      and row["name"] == "mcp_robot_" + call.tool
                      and (provider_id is None or provider_id == native_id),
                      "Antigravity tool differs from the sealed response")
        if row["phase"] == "PreToolUse":
            self._require(self.pre is None and call.at_ns <= row["at_ns"], "Reordered Antigravity tool")
            self._require(native_id not in self.native_ids, "Repeated Antigravity call identity")
            self.native_ids.add(native_id)
            self.pre = row
            return
        self._require(row["phase"] == "PostToolUse" and self.rpc is not None
                      and self.pre["call_id"] == native_id and self.rpc <= row["at_ns"]
                      and not row["transport_error"], "Missing or broken Antigravity tool result")
        self.evaluation.delivered(call.call_id, row["at_ns"], request_id=call.request_id)
        self.results.append((native_id, row["name"]))
        self.pending.popleft()
        self.pre = self.rpc = None

    def collect_evidence(self):
        # Hooks close the append-only record before returning to the CLI.
        self._require(self.probe.is_file(), "Missing Antigravity hook recording")
        with self.probe.open("rb") as stream:
            self._require(stream.seek(0, 2) >= self.offset, "Truncated Antigravity hooks")
            stream.seek(self.offset)
            while line := stream.readline(65537):
                self._require(len(line) <= 65536, "Oversized Antigravity hook")
                if not line.endswith(b"\n"):
                    break
                self._hook(json.loads(line))
                self.offset = stream.tell()

    def observe_rpc(self, meta, rpc_id, at_ns):
        self.collect_evidence()
        self._conversation(meta.get("antigravity.google/conversation_id"))
        self._conversation(meta.get("antigravity.google/root_conversation_id"))
        token = re.fullmatch(r"([^:]+):(\d+)", meta.get("progressToken", ""))
        self._require(token and self.pre and self.rpc is None and self.pre["at_ns"] <= at_ns
                      and int(token[2]) == self.pre["step"] and token[1] == (self.channel or token[1]),
                      "Unidentified or reordered Antigravity MCP request")
        self.channel, self.rpc = token[1], at_ns
        _, call, _ = self.pending[0]
        self.evaluation.bind(call.call_id, rpc_id, at_ns, request_id=call.request_id)

    def observe_native(self, event):
        ev = self.evaluation
        with ev.condition:
            if event["event"] == "init":
                self._conversation(event["conversation_id"])
                self._require(not self.initialized and event["init"]["model"] == self.model,
                              "Antigravity init model mismatch")
                self.initialized = True
            elif event["event"] == "step_update":
                s = event["step_update"]
                self._conversation(s["conversation_id"])
                kind = s["step_type"]
                if s["state"] in ("DONE", "ERROR"):
                    self._require(kind == "tool" or s["state"] == "DONE", "Failed Antigravity response")
                    evidence = s.get("tool_name") if kind == "tool" else s.get("usage")
                    i = s["step_index"]
                    self._require(self.native.setdefault(i, (kind, evidence)) == (kind, evidence),
                                  "Conflicting Antigravity step")
            elif self.submitted(event):
                result = event["result"]
                self._conversation(result["conversation_id"])
                self.collect_evidence()
                self._require(self.initialized and not self.inference and self.last_end
                              and not self.last_end.calls and self.last_end.outcome == "completed"
                              and not self.last_end.final and result.get("response", "").strip()
                              and not result.get("error") and result.get("finished_reason") in (None, "stop")
                              and self.offset == self.probe.stat().st_size
                              and result.get("num_turns") == 1 and self.native == dict(enumerate(self.steps)),
                              "Incomplete Antigravity submission or conflicting native evidence")
                totals = {k: sum(data[k] for kind, data in self.steps if kind == "agent_response")
                          for k in ("input_tokens", "output_tokens", "thinking_tokens", "cache_read_tokens", "total_tokens")}
                self._require(result.get("usage") == totals, "Antigravity usage mismatch")
                self.last_end = replace(self.last_end, final=True)
                ev.emit(self.last_end)

    def adapter_receipts(self, timed_out):
        ev = self.evaluation
        if (not self.initialized or not self.last_end or not self.provider_identity
                or self.offset != self.probe.stat().st_size
                or (not timed_out and (not self.last_end.final or self.pending or self.inference))):
            ev.failures.add("incomplete_telemetry")
        model, level = self.provider_identity or (None, None)
        return [dict(request=r.id, model=r.model, provider_model=model, thinking_level=level,
                     version_cli=self.verified_version, effort=None, effort_source="invocation",
                     tier=None, timing_source=r.timing_source) for r in ev.requests() if r.status == "completed"]
