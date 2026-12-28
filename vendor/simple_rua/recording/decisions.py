"""A serial agent can start a tool before the last bytes of a response arrive.

Each request forks a response stream and a serial chain of tool calls. Both
must finish before the next request. Host gaps are *never* edges of the graph.
Only external inputs are frozen. Controller and sensor costs come from the
current simulation, or from its immutable measurement for a time-only audit.
"""
from bisect import bisect_right
import json
import time

FORMAT = "simple-rua.decisions.v1"


class MissingEvidence(Exception):
    """Fail the episode rather than returning an infrastructure error as robot feedback."""


def ns(value):
    if type(value) is not int or value < 0:
        raise MissingEvidence(f"Invalid duration {value!r}")
    return value


def program(requests, native, sends, through):
    """Resolve monotonic host evidence into offsets relative to each request."""
    groups = []
    starts = []
    for req in requests:
        if req.start_ns is None:
            raise MissingEvidence(f"No dispatch for request {req.id}")
        if req.start_ns > through:
            continue
        if starts and req.start_ns < starts[-1] + groups[-1]["duration_ns"]:
            raise MissingEvidence("Overlapping provider requests need explicit dependency evidence")
        starts.append(req.start_ns)
        end = min(through, req.end_ns if req.end_ns is not None else through)
        groups.append(dict(request=req.id, duration_ns=ns(end - req.start_ns), calls=[]))
    if not groups:
        raise MissingEvidence("No remote request measurements")
    activities = [(at, dict(id=i, tool=name)) for i, name, at in sends]
    for a, b in native:
        if a <= through:
            activities.append((a, dict(native_ns=ns(min(b, through) - a))))
    for at, event in sorted(activities, key=lambda x: x[0]):
        i = bisect_right(starts, at) - 1
        if i < 0:
            raise MissingEvidence("Tool started before any measured request")
        group = groups[i]
        event["at_ns"] = min(group["duration_ns"], at - starts[i])
        group["calls"].append(event)
    return groups


def schedule(groups, costs, scripts=None, *, limit=None):
    """Return (end, portal starts). Truncate the *original* graph at the deadline.

    When adding reference costs, preserve each original branch's observed
    duration even if it ended at the deadline. Do not clamp the second clock.
    """
    original = reference = 0
    starts = {}
    for group in groups:
        length = ns(group["duration_ns"])
        if limit is not None:
            length = min(length, limit - original)
        tool = priced = 0
        for event in group["calls"]:
            offset = ns(event["at_ns"])
            if offset > group["duration_ns"]:
                raise MissingEvidence("Call offset exceeds its response")
            tool = max(tool, offset)
            if limit is not None and original + tool >= limit:
                return reference + max(priced, limit-original), starts
            priced = max(priced, offset)
            if "native_ns" in event:
                duration = ns(event["native_ns"])
            else:
                key = event["id"]
                if key != len(starts)+1:
                    raise MissingEvidence(f"Nonsequential call {key}")
                starts[key] = original + tool
                if key not in costs:
                    if scripts is None:
                        return starts[key], starts
                    raise MissingEvidence(f"Missing tool duration {key}")
                duration = ns(costs[key])
                if event["tool"] == "run":
                    if duration:
                        raise MissingEvidence("A script changed the online clock")
                    if scripts is not None:
                        priced += ns(scripts[key])
            if limit is not None:
                duration = min(duration, limit-original-tool)
            tool += duration
            priced += duration
        original += max(length, tool)
        reference += max(length, priced)
        if original == limit:
            break
    return reference, starts


class Decisions:
    """Online driver input shared by measured and frozen decisions."""

    def __init__(self, *, limit_ns, evidence=None, frozen=None):
        if (evidence is None) == (frozen is None):
            raise ValueError("Supply exactly one of telemetry or frozen decisions")
        self.limit = limit_ns
        self.evidence = evidence
        self.sends, self.costs, self.starts = [], {}, {}
        self.groups = frozen
        self.last_poll = 0

    def _measure(self, through=None):
        if self.evidence is None:
            return
        requests = self.evidence.requests(through_ns=through, final=through is None)
        if through is None and any(r.end_ns is None for r in requests):
            raise MissingEvidence("Session ended with open request")
        self.groups = program(requests, self.evidence.native_intervals(), self.sends,
                              through if through is not None else time.monotonic_ns())

    def _schedule(self):
        end, starts = schedule(self.groups, self.costs, limit=self.limit)
        for key, stamp in self.starts.items():
            if starts.get(key) != stamp:
                raise MissingEvidence(f"Telemetry changed committed call {key}")
        return end, starts

    def before(self, key, tool, sent_ns, now_ns):
        self.sends.append((key, tool, sent_ns))
        self._measure(sent_ns)
        _, starts = self._schedule()
        if key not in starts:
            return self.limit
        expected = next(c for g in self.groups for c in g["calls"] if c.get("id") == key)
        if expected["tool"] != tool or starts[key] < now_ns:
            raise MissingEvidence(f"Unexpected call {key} {tool} at {now_ns}")
        self.starts[key] = starts[key]
        return starts[key]

    def after(self, key, now_ns):
        self.costs[key] = ns(now_ns - self.starts[key])

    def finish(self, now_ns):
        self._measure()
        end, starts = self._schedule()
        if starts.keys() != self.costs.keys() or end < now_ns:
            raise MissingEvidence("Unfinished decision sequence")
        return end

    def poll(self, now_ns):
        if not self.evidence:
            return None
        stamp = time.monotonic_ns()
        if stamp - self.last_poll < 250_000_000:
            return None
        self.last_poll = stamp
        requests = self.evidence.requests()
        if not requests or any(r.start_ns is None for r in requests):
            return None
        # Do not extrapolate a late OTLP packet into the deadline. Wait for
        # proof that a response was pending or completed through the cutoff.
        known = max(max([r.end_ns or r.start_ns, *r.points.values()]) for r in requests)
        if known <= max((t for _, _, t in self.sends), default=0):
            return None
        groups = program(requests, self.evidence.native_intervals(), self.sends, known)
        end, _ = schedule(groups, self.costs, limit=self.limit)
        if end >= self.limit:
            self.groups = groups
            return end

    def save(self, trace, end):
        """Write inputs separately from observed durations. Never feed these costs to Newton."""
        finish, starts = self._schedule()
        if finish != end or starts.keys() != self.costs.keys():
            raise MissingEvidence("Recorded endpoint is inconsistent with decision evidence")
        calls, errors = {}, set()
        with (trace/"session.jsonl").open() as stream:
            for row in map(json.loads, stream):
                if row.get("source") == "environment":
                    continue
                if row["event"] == "tool.begin":
                    calls[row["id"]] = row
                elif row["event"] == "tool.end" and "result" not in row:
                    errors.add(row["id"])
        if not self.costs.keys() <= calls.keys():
            raise MissingEvidence("Missing portal arguments")
        for group in self.groups:
            for event in group["calls"]:
                if event.get("id") in calls:
                    args = calls[event["id"]]["arguments"]
                    if "arguments" in event and event["arguments"] != args:
                        raise MissingEvidence(f"Arguments changed during replay: {event['id']}")
                    event["arguments"] = args
                    # Rejected tool inputs can be part of a successful interaction.
                    # Deadline interruptions are handled separately by the driver.
                    key = event["id"]
                    if key in errors and key in self.starts and self.starts[key] + self.costs[key] < self.limit:
                        event["rejected"] = True
        payload = dict(schema=FORMAT, requests=self.groups)
        (trace/"decisions.json").write_text(json.dumps(payload, indent=2, allow_nan=False))
        costs = [dict(call=k, start_ns=self.starts[k], duration_ns=v) for k, v in self.costs.items()]
        (trace/"target_costs.json").write_text(json.dumps(dict(online_ns=end, tools=costs), indent=2))
