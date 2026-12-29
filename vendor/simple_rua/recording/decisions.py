"""Frozen serial programs for reference demonstrations and historical replays."""
import json

FORMAT = "simple-rua.decisions.v1"


class MissingEvidence(Exception):
    """Fail the episode rather than returning an infrastructure error as robot feedback."""


def ns(value):
    if type(value) is not int or value < 0:
        raise MissingEvidence(f"Invalid duration {value!r}")
    return value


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
    """Execute an existing serial program. New agent sessions use StreamDecisions."""

    def __init__(self, *, limit_ns, frozen):
        if not frozen:
            raise ValueError("Expected a nonempty serial program")
        self.limit = ns(limit_ns)
        self.costs, self.starts = {}, {}
        self.groups = frozen

    def _schedule(self):
        end, starts = schedule(self.groups, self.costs, limit=self.limit)
        for key, stamp in self.starts.items():
            if starts.get(key) != stamp:
                raise MissingEvidence(f"Telemetry changed committed call {key}")
        return end, starts

    def before(self, key, tool, sent_ns, now_ns):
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
        end, starts = self._schedule()
        if starts.keys() != self.costs.keys() or end < now_ns:
            raise MissingEvidence("Unfinished decision sequence")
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
