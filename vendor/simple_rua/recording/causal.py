"""Causal clock for Adapter v1. This module has no I/O, wall clock, client or simulator dependencies."""

from simple_rua.agents.adapter import AllOf, AnyOf, Immediate, InferenceEnd, ToolResult
from .decisions import MissingEvidence, ns

FORMAT = "simple-rua.decisions.v2"


def expression(condition, request_id, previous):
    """Freeze a pure policy against the identities in its legal prefix."""
    match condition:
        case Immediate():
            return "now"
        case InferenceEnd(key) if key == request_id:
            return "end"
        case ToolResult(key) if key in previous:
            return {"result": previous[key]}
        case AllOf(terms) | AnyOf(terms):
            op = "all" if isinstance(condition, AllOf) else "any"
            return {op: [expression(term, request_id, previous) for term in terms]}
        case _:
            raise MissingEvidence(f"Unknown or forward dependency in {request_id}: {condition!r}")


def requires_end(gate):
    if gate == "end":
        return True
    if isinstance(gate, dict):
        if "all" in gate:
            return any(map(requires_end, gate["all"]))
        if "any" in gate:
            return all(map(requires_end, gate["any"]))
    return False


def ready(gate, end, results):
    """Earliest readiness. None means the condition still lacks a predecessor."""
    if gate == "now":
        return 0
    if gate == "end":
        return end
    if not isinstance(gate, dict) or len(gate) != 1:
        raise MissingEvidence(f"Invalid gate {gate!r}")
    op, terms = next(iter(gate.items()))
    if op == "result":
        if type(terms) is not int or terms not in results:
            raise MissingEvidence(f"Invalid result dependency {terms!r}")
        return results[terms]
    if not isinstance(terms, list) or op not in ("any", "all") or (op == "any" and not terms):
        raise MissingEvidence(f"Invalid gate {gate!r}")
    values = [ready(term, end, results) for term in terms]
    if op == "any":
        return min((x for x in values if x is not None), default=None)
    return None if None in values else max(values, default=0)


def release(gate, end, results, earliest, delay):
    at = ready(gate, end, results)
    if at is None:
        return None
    return max(earliest, at) + ns(delay)


def cost(row):
    """The robot is occupied until motion completion, independently of camera delivery."""
    duration = ns(row["duration_ns"])
    busy = row.get("busy_ns")
    if busy is not None and ns(busy) > duration:
        raise MissingEvidence("Actuator occupancy exceeds service time")
    return duration, busy


def executed_script(call):
    """A rejected argument list completes a tool call without starting a script."""
    return call.get("tool") == "run" and not call.get("rejected")


def _selected(gate, online):
    """Reprice only the predecessor that won online. A tie keeps declaration order."""
    if online is not None and isinstance(gate, dict):
        if "any" in gate:
            winner = min(gate["any"], key=lambda term: ready(term, *online))
            return _selected(winner, online)
        if "all" in gate:
            return {"all": [_selected(term, online) for term in gate["all"]]}
    return gate


def schedule(groups, rows, scripts=None, *, limit):
    """Rebuild the original graph or reprice its executed scripts, without changing the cut."""
    if not groups or type(limit) is not int or limit <= 0:
        raise MissingEvidence("Expected a nonempty stream and a positive deadline")
    by_id = {ns(row["call"]): row for row in rows}
    if len(by_id) != len(rows):
        raise MissingEvidence("Repeated cost record")
    if scripts is not None:
        # A response may have crossed the original deadline. Reprice only its admitted prefix.
        if set(scripts) != {c["id"] for g in groups for c in g["calls"] if executed_script(c)}:
            raise MissingEvidence("Script cost coverage differs from the executed prefix")
        prefix = {}
        original, _ = _schedule(groups, by_id, None, limit, prefix)
        end, starts = _schedule(groups, by_id, scripts, limit, prefix)
        return max(original, end), starts
    return _schedule(groups, by_id, None, limit, {})


def _schedule(groups, by_id, scripts, limit, prefix):
    starts, seen, rpcs = {}, set(), set()
    base = actuator = last_issue = finish = 0
    prev, end, results, online = None, 0, {}, None
    for i, group in enumerate(groups):
        rid = group["request"]
        if not isinstance(rid, str) or not rid or rid in seen:
            raise MissingEvidence("Missing or repeated attempt")
        seen.add(rid)
        if "cutoff" in group and i != len(groups) - 1:
            raise MissingEvidence("Request after the episode cutoff")
        if prev is not None:
            predecessor = release(_selected(prev["resume"], online), end, results, end, group["delay_ns"])
            if predecessor is None or prev["final"]:
                raise MissingEvidence("Illegal inference restart")
            base = predecessor
        elif ns(group["delay_ns"]) != 0:
            raise MissingEvidence("The first request fixes the clock origin")
        length = ns(group["duration_ns"])
        if scripts is not None:
            original_base, online = prefix[rid]
            length = min(length, max(0, limit - original_base))
            base -= max(0, original_base - limit)
        end = base + length
        if group["outcome"] not in ("completed", "failed", "cancelled") or type(group["final"]) is not bool:
            raise MissingEvidence("Invalid attempt outcome")
        if group["final"] and group["outcome"] != "completed":
            raise MissingEvidence("Failed attempt submitted")
        results, ids = {}, set()
        last_offset = 0
        for call in group["calls"]:
            key = call["id"]
            rpc = call["rpc_id"]
            if type(rpc) not in (str, int) or (isinstance(rpc, str) and not rpc.strip()) or rpc in rpcs:
                raise MissingEvidence("Missing or repeated RPC identity")
            rpcs.add(rpc)
            if (not all(isinstance(call[x], str) and call[x].strip() for x in ("tool", "call_id"))
                    or type(call["upper_bound"]) is not bool or not isinstance(call["arguments"], dict)):
                raise MissingEvidence("Invalid command record")
            if type(key) is not int or key != len(starts) + 1 or call["call_id"] in ids:
                raise MissingEvidence("Repeated or out-of-order call")
            ids.add(call["call_id"])
            offset = ns(call["at_ns"])
            if not last_offset <= offset <= length:
                raise MissingEvidence("Invalid emission order or response boundary")
            last_offset = offset
            gate = call["dispatch"]
            if call["upper_bound"] and (offset != length or not requires_end(gate)):
                raise MissingEvidence("Unproved upper bound")
            issue = release(_selected(gate, online), end, results, base + offset, call["delay_ns"])
            if issue is None:
                raise MissingEvidence("Unresolved dispatch dependency")
            if scripts is None:
                if issue < last_issue or issue >= limit:
                    raise MissingEvidence("Unordered or expired dispatch")
            else:
                # Repricing cannot reverse the established FIFO submission order.
                issue = max(issue, last_issue)
            starts[key] = last_issue = issue
            if key not in by_id:
                raise MissingEvidence(f"Missing tool cost {key}")
            if scripts is None and ns(by_id[key]["start_ns"]) != issue:
                raise MissingEvidence(f"Tool {key} did not start at its causal boundary")
            duration, busy = cost(by_id[key])
            service = issue
            if busy is not None:
                service = max(service, actuator)
                actuator = service + busy
            if call["tool"] == "run":
                if duration or busy is not None:
                    raise MissingEvidence("A script changed the online clock")
                if scripts is not None and executed_script(call):
                    duration = ns(scripts[key])
            results[key] = service + duration
            finish = max(finish, results[key])
        if scripts is None:
            ready(group["resume"], end, results)
            prefix[rid] = base, (end, results)
        finish = max(finish, end)
        prev = group
    if starts.keys() != by_id.keys():
        raise MissingEvidence("Orphan tool costs")
    if "cutoff" in prev:
        # The original causal witness can be a known next dispatch beyond the deadline.
        boundary = prev["cutoff"]
        offset = ns(boundary["at_ns"])
        if not last_offset <= offset <= prev["duration_ns"]:
            raise MissingEvidence("Cutoff command outside its response")
        if boundary["upper_bound"] and (offset != prev["duration_ns"] or not requires_end(boundary["dispatch"])):
            raise MissingEvidence("Unproved cutoff emission bound")
        target = release(_selected(boundary["dispatch"], online), base + prev["duration_ns"], results, base + offset,
                         boundary["delay_ns"])
        if target is None or target < limit:
            raise MissingEvidence("Unproved deadline")
        if scripts is None:
            prefix[None] = target
        # The part of the dispatch delay after D was never executed. Preserve
        # only the causal shift of the observed prefix under new script costs.
        finish = max(finish, limit + target - prefix[None])
    if scripts is None and finish < limit and not prev["final"]:
        raise MissingEvidence("A natural end requires an explicit submission")
    return (min(limit, finish) if scripts is None else finish), starts
