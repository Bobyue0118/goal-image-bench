"""Online reduction for a single ordered source, its pending RPCs and a frozen replay."""
from dataclasses import dataclass
import json

from .causal import FORMAT, expression, ready, release, requires_end, schedule
from .decisions import MissingEvidence, ns


@dataclass(frozen=True)
class Boundary:
    kind: str
    at: int = 0
    call: dict | None = None


WAIT = Boundary("evidence")
BLOCKED = Boundary("result")


def _arrival(condition, end, results, done, floor):
    """Distinguish a blocked source from a result whose confirmation is still in flight."""
    at = ready(condition, end, results)
    possible = {k: (v if v is not None else 0 if k in done else None) for k, v in results.items()}
    if at is not None:
        # An already released result can have a late client marker. Wait if
        # it could win a disjunction and change the measured residual.
        if at > floor and ready(condition, end or 0, possible) < at:
            return WAIT
        return at
    if ready(condition, end, possible) is not None:
        return WAIT
    # An unsealed stream may still close without waiting for the robot.
    if end is None and ready(condition, 0, possible) is not None:
        return WAIT
    return BLOCKED


class StreamDecisions:
    """Source timestamps become durations on the edges that actually caused each transition."""

    streaming = True

    def __init__(self, *, limit_ns, evidence=None, frozen=None):
        if (evidence is None) == (frozen is None):
            raise ValueError("Expected exactly one source of decisions")
        if evidence is not None and not evidence.v1:
            raise ValueError("Expected Harness Adapter v1")
        self.limit = ns(limit_ns)
        if not self.limit or frozen == []:
            raise MissingEvidence("Expected a positive deadline and a nonempty decision stream")
        self.evidence = evidence
        self.groups = [] if frozen is None else frozen
        self.frozen = frozen is not None
        self.attempt = -1
        self.base = self.index = 0
        self.starts, self.finishes, self.rpc, self.costs = {}, {}, {}, {}
        self.last_sent = self.last_emitted = 0
        self._pending = None

    def arrive(self, sender):
        if self.evidence:
            self.evidence.observe_rpc(sender.pop("mcp_meta", {}), sender["rpc_id"], sender["sent_ns"])

    def _ack(self, rid, call):
        ev = self.evidence
        cid, k = call["call_id"], call["id"]
        stamp = ev.deliveries.get((rid, cid))
        if (None, cid) in ev.deliveries:
            if stamp is not None:
                raise MissingEvidence(f"Ambiguous delivery identity {cid}")
            stamp = ev.deliveries[None, cid]
        if stamp is not None:
            if k not in self.finishes or self.rpc[k] not in ev.returned or stamp < ev.returned[self.rpc[k]]:
                raise MissingEvidence(f"Client accepted {cid} before its result")
        return stamp

    def _attempt(self, start, delay):
        new = dict(request=start.request_id, delay_ns=ns(delay), calls=[])
        self.groups.append(new)
        return new

    def _confirm(self, g, start):
        ev = self.evidence
        rid = start.request_id
        e = ev.ends.get(rid)
        if e is None:
            return None
        g.update(duration_ns=ns(e.at_ns - start.at_ns), final=e.final, outcome=e.outcome)
        if len(g["calls"]) == len(e.calls):
            calls = tuple(ev.calls.get(rid, {})[j] for j in range(len(e.calls)))
            refs = {c["call_id"]: c["id"] for c in g["calls"]}
            g["resume"] = expression(ev.harness.resume_condition(e, calls), rid, refs)
        return e

    def _live_call(self, g, start, end, packet):
        ev = self.evidence
        rid, idx = start.request_id, self.index
        calls = ev.calls.get(rid, {})
        if idx not in calls:
            return WAIT
        call = calls[idx]
        gate = expression(ev.harness.dispatch_condition(call, tuple(calls[j] for j in range(idx))),
                          rid, {c["call_id"]: c["id"] for c in g["calls"]})
        if call.upper_bound and (not requires_end(gate) or (end and call.at_ns != end.at_ns)):
            raise MissingEvidence("Estimated emission lacks a mandatory end gate")
        if call.upper_bound and not end:
            return WAIT
        host = {c["id"]: self._ack(rid, c) for c in g["calls"]}
        dep = _arrival(gate, end.at_ns if end else None, host, self.finishes, call.at_ns)
        if isinstance(dep, Boundary):
            if dep == BLOCKED and packet is not None:
                raise MissingEvidence("RPC arrived before its prerequisite was returned")
            if end is None:
                # The next dispatch is gated. Wait for the independent native
                # end marker before advancing a blocked call up to the deadline.
                return WAIT
            return dep
        if packet is None:
            return WAIT
        rpc = packet.sender["rpc_id"]
        if rpc not in ev.bindings:
            return WAIT
        req, cid, sent = ev.bindings[rpc]
        if (req is not None and req != rid) or cid != call.call_id or call.tool != packet.tool:
            raise MissingEvidence(f"RPC {rpc!r} does not match {rid}/{call.call_id}")
        if sent > ev.ingress[rpc] or sent < self.last_sent or call.at_ns < self.last_emitted:
            raise MissingEvidence(f"Out-of-order emission or dispatch at {rid}/{cid}")
        lag = ns(sent - max(call.at_ns, dep))
        return dict(id=len(self.starts) + 1, tool=call.tool, call_id=cid, at_ns=ns(call.at_ns - start.at_ns),
                    upper_bound=call.upper_bound, dispatch=gate, delay_ns=lag, rpc_id=rpc)

    def _results(self, g):
        return {c["id"]: self.finishes.get(c["id"]) for c in g["calls"][:self.index]}

    def _next(self, packet):
        ev = self.evidence
        ordered = ev.ordered() if ev else ()
        if ev and (len(ordered) < len(self.groups) or
                   any(s.request_id != g["request"] for s, g in zip(ordered, self.groups))):
            raise MissingEvidence("Delayed evidence changed the committed request order")
        if self.attempt < 0:
            if ev:
                if not ordered:
                    return WAIT
                self._attempt(ordered[0], 0)
            self.attempt = 0
        while True:
            i = self.attempt
            g = self.groups[i]
            if ev:
                start = ordered[i]
                end = self._confirm(g, start)
                more = not end or self.index < len(end.calls)
            else:
                more = self.index < len(g["calls"])
            response = self.base + g["duration_ns"] if "duration_ns" in g else None
            results = self._results(g)
            if more:
                call = self._live_call(g, start, end, packet) if ev else g["calls"][self.index]
                if isinstance(call, Boundary):
                    return call
                at = release(call["dispatch"], response, results, self.base + call["at_ns"], call["delay_ns"])
                if at is None:
                    return BLOCKED
                if at >= self.limit:
                    if ev:
                        if response is None:
                            return WAIT
                        g["resume"] = "now"  # no successor is admitted at the cutoff
                        g["cutoff"] = {k: v for k, v in call.items() if k != "id"}
                    return Boundary("finish", self.limit)
                if packet is None:
                    return WAIT
                if call["id"] != len(self.starts) + 1 or call["tool"] != packet.tool:
                    raise MissingEvidence("Unexpected tool or order during replay")
                if not ev and call["arguments"] != packet.args:
                    raise MissingEvidence("Frozen call arguments changed")
                if ev:
                    g.pop("cutoff", None)
                return Boundary("dispatch", at, call)
            if "cutoff" in g:
                return Boundary("finish", self.limit)
            if g["final"]:
                if len(self.finishes) < len(self.starts):
                    return BLOCKED
                if ev and any(self._ack(row["request"], c) is None for row in self.groups for c in row["calls"]):
                    return WAIT
                if (ev and len(ordered) != i + 1) or (not ev and len(self.groups) != i + 1) or packet:
                    raise MissingEvidence("Action after episode submission")
                return Boundary("finish", min(self.limit, max(response, max(self.finishes.values(), default=0))))
            if response >= self.limit:
                return Boundary("finish", self.limit)
            resume = release(g["resume"], response, results, response, 0)
            if resume is None:
                return BLOCKED
            if ev:
                if i + 1 >= len(ordered):
                    return WAIT
                following = ordered[i + 1]
                host = {c["id"]: self._ack(start.request_id, c) for c in g["calls"]}
                dep = _arrival(g["resume"], end.at_ns, host, self.finishes, end.at_ns)
                if isinstance(dep, Boundary):
                    return dep
                delay = ns(following.at_ns - max(end.at_ns, dep))
                self._attempt(following, delay)
            elif i + 1 >= len(self.groups):
                if len(self.finishes) < len(self.starts):
                    return BLOCKED
                raise MissingEvidence("Replay has no final submission")
            self.attempt += 1
            self.base = resume + self.groups[self.attempt]["delay_ns"]
            self.index = 0

    def plan(self, packet=None):
        """Return the next safe boundary, or distinguish missing evidence from a proven wait."""
        if self._pending is not None:
            return self._pending
        ev = self.evidence
        if ev:
            with ev.condition:
                ev.refresh()
                if ev.violations:
                    raise MissingEvidence("Prohibited native tool")
                boundary = self._next(packet)
        else:
            boundary = self._next(packet)
        if boundary.kind == "dispatch":
            self._pending = boundary
        return boundary

    def begin(self, boundary, packet):
        if boundary != self._pending:
            raise MissingEvidence("Dispatch was not the next confirmed boundary")
        call, at = boundary.call, boundary.at
        self._pending = None
        k = call["id"]
        if self.starts and at < self.starts[k - 1]:
            raise MissingEvidence("Dispatch reversed the deployment clock")
        if self.evidence:
            rid = self.groups[-1]["request"]
            rpc = call["rpc_id"]
            self.rpc[k] = rpc
            self.last_sent = self.evidence.bindings[rpc][2]
            self.last_emitted = self.evidence.calls[rid][self.index].at_ns
            call["arguments"] = packet.args
            self.groups[-1]["calls"].append(call)
        self.starts[k] = at
        self.index += 1
        return k

    def complete(self, key, now, *, service=None, freed=None):
        if key in self.finishes or key not in self.starts:
            raise MissingEvidence("Unexpected completion")
        # A result can win a disjunction before the other known prerequisite.
        # Recompute a planned dispatch at this earlier boundary.
        self._pending = None
        self.finishes[key] = now
        start = self.starts[key]
        row = dict(call=key, start_ns=start, duration_ns=ns(now - (start if service is None else service)))
        if service is not None:
            if service < start:
                raise MissingEvidence("Motion started before dispatch")
            row["busy_ns"] = ns((now if freed is None else freed) - service)
        self.costs[key] = row
        if self.evidence and now < self.limit:
            self.evidence.mark_returned(self.rpc[key])

    def save(self, trace, end):
        if not self.groups or set(self.starts) != set(self.finishes):
            raise MissingEvidence("Cannot seal an incomplete stream")
        if end == self.limit and "resume" not in self.groups[-1]:
            # The interrupted physical call prevents later members of a sealed batch from starting.
            self.groups[-1]["resume"] = "now"
        if self.evidence:
            self.evidence.refresh(final=True)
            with self.evidence.condition:
                certify(self.evidence, self.groups, timed_out=end == self.limit)
                for k, rpc in self.rpc.items():
                    if self.finishes[k] < self.limit and rpc not in self.evidence.returned:
                        raise MissingEvidence("Missing client return boundary")
        rows = [self.costs[k] for k in sorted(self.costs)]
        if schedule(self.groups, rows, limit=self.limit) != (end, self.starts):
            raise MissingEvidence("Frozen program changed the recorded clock")
        for name, payload in (("decisions", dict(schema=FORMAT, requests=self.groups)),
                              ("target_costs", dict(online_ns=end, tools=rows))):
            (trace / f"{name}.json").write_text(json.dumps(payload, indent=2, allow_nan=False))

def certify(ev, groups, *, timed_out):
    """Check the frozen delays against the complete source evidence, including late confirmations."""
    ids = [g["request"] for g in groups]
    if [s.request_id for s in ev.ordered()][:len(ids)] != ids:
        raise MissingEvidence("Changed inference order")
    unscoped = {cid for rid, cid in ev.deliveries if rid is None}
    unscoped.update(cid for rid, cid, _ in ev.bindings.values() if rid is None)
    seen, rpcs = set(), set()
    last_send = previous = 0
    results = {}
    for i, group in enumerate(groups):
        rid = group["request"]
        start = ev.starts[rid].at_ns
        end = ev.ends.get(rid)
        if (not end or end.at_ns - start != group["duration_ns"] or end.final != group["final"]
                or end.outcome != group["outcome"]):
            raise MissingEvidence("Incomplete or revised response evidence")
        if i:
            gate = ready(groups[i-1]["resume"], previous, results)
            if gate is None or ns(start - max(previous, gate)) != group["delay_ns"]:
                raise MissingEvidence("Unproved inference restart delay")
        previous, results = end.at_ns, {}
        if (not timed_out or i < len(groups)-1) and len(group["calls"]) != len(end.calls):
            raise MissingEvidence("Unexecuted accepted tool")
        calls = group["calls"]
        if "cutoff" in group:
            if not timed_out or i + 1 != len(groups):
                raise MissingEvidence("Unexpected cutoff")
            calls = [*calls, group["cutoff"]]
        for index, call in enumerate(calls):
            cid, rpc = call["call_id"], call["rpc_id"]
            c = ev.calls.get(rid, {}).get(index)
            if (c is None or (c.call_id, c.tool, c.at_ns - start, c.upper_bound)
                    != (cid, call["tool"], call["at_ns"], call["upper_bound"])):
                raise MissingEvidence("Source call changed")
            if cid in seen and cid in unscoped:
                raise MissingEvidence(f"Request identity required for repeated call {cid}")
            seen.add(cid)
            if rpc in rpcs or rpc not in ev.ingress or rpc not in ev.bindings:
                raise MissingEvidence("Unmatched RPC identity")
            rpcs.add(rpc)
            owner, key, sent = ev.bindings[rpc]
            gate = ready(call["dispatch"], previous, results)
            if (owner not in (None, rid) or key != cid or not last_send <= sent <= ev.ingress[rpc]
                    or gate is None or ns(sent - max(c.at_ns, gate)) != call["delay_ns"]):
                raise MissingEvidence("Unproved command dispatch delay")
            last_send = sent
            stamp = ev.deliveries.get((rid, cid), ev.deliveries.get((None, cid)))
            if index == len(group["calls"]):
                if stamp is not None or rpc in ev.returned:
                    raise MissingEvidence("A command at the cutoff produced a result")
                continue
            if stamp is None:
                if not timed_out or rpc in ev.returned:
                    raise MissingEvidence("Missing client delivery")
            elif rpc not in ev.returned or stamp < ev.returned[rpc]:
                raise MissingEvidence("Unproved robot result")
            results[call["id"]] = stamp
    if not timed_out:
        if set(ids) != ev.starts.keys() or set(ids) != ev.ends.keys() or not ev.calls.keys() <= set(ids):
            raise MissingEvidence("Unaccounted inference evidence")
        if (rpcs != ev.bindings.keys() or rpcs != ev.ingress.keys() or rpcs != ev.returned.keys()
                or len(ev.deliveries) != len(rpcs)):
            raise MissingEvidence("Unmatched RPC identity or delivery")
