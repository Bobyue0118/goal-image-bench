"""Session-local facts for Harness Adapter v1. All times are source monotonic ns."""
from dataclasses import asdict, replace
from datetime import datetime
import json
from pathlib import Path
import threading
import time

from simple_rua.recording.decisions import MissingEvidence, ns
from .adapter import InferenceEnded, InferenceStarted, ToolCallEmitted
from .base import ModelRequest

EVENTS = {"start": InferenceStarted, "call": ToolCallEmitted, "end": InferenceEnded}


def calibrate():
    """Bracket a wall-clock read on this host's monotonic time line."""
    a = time.monotonic_ns()
    wall = time.time_ns()
    b = time.monotonic_ns()
    return b - a, (a + b) // 2 - wall


def utc_ns(stamp):
    seconds, fraction = stamp.removesuffix("Z").split(".")
    base = int(datetime.fromisoformat(seconds + "+00:00").timestamp())
    return base * 10**9 + int(fraction.ljust(9, "0"))


def identity(value):
    if not isinstance(value, str) or not value.strip():
        raise MissingEvidence(f"Expected a nonempty string identifier, got {value!r}")
    return value


def rpc(value):
    if type(value) is int:
        return value
    return identity(value)


def put(table, key, value):
    if table.setdefault(key, value) != value:
        raise MissingEvidence(f"Conflicting adapter records for {key!r}")


def appended(path, offset):
    """Read only growing files. Leave a partial final line for the next snapshot."""
    size = path.stat().st_size
    if size < offset:
        raise MissingEvidence("Adapter probe was truncated")
    if size == offset:
        return
    with path.open("rb") as stream:
        stream.seek(offset)
        while line := stream.readline(65537):
            if len(line) > 65536:
                raise MissingEvidence("Oversized adapter record")
            yield stream.tell(), line


class AdapterEvidence:
    """Collectors can report facts late. Never backdate evidence to its receipt time."""

    def __init__(self):
        self.condition = threading.Condition()
        self.failures = set()
        self.starts, self.ends, self.calls = {}, {}, {}
        self.bindings, self.deliveries = {}, {}
        self.ingress, self.returned = {}, {}
        self._offsets, self._pending = {}, set()
        self._buffers = {}
        self._error = None
        self._log = []

    def fail(self, reason):
        with self.condition:
            self._error = self._error or str(reason)
            self.failures.add("adapter_evidence")
            self.condition.notify_all()

    def _record(self, kind, **row):
        self._log.append(dict(kind=kind, recorded_ns=time.monotonic_ns(), **row))
        self.changed()

    def changed(self):
        self.condition.notify_all()

    def emit(self, event):
        with self.condition:
            try:
                rid = identity(event.request_id)
                ns(event.at_ns)
                if isinstance(event, InferenceStarted):
                    put(self.starts, rid, event)
                    kind = "start"
                elif isinstance(event, ToolCallEmitted):
                    identity(event.call_id)
                    identity(event.tool)
                    ns(event.index)
                    if type(event.upper_bound) is not bool:
                        raise MissingEvidence("Invalid emission bound flag")
                    put(self.calls.setdefault(rid, {}), event.index, event)
                    kind = "call"
                elif isinstance(event, InferenceEnded):
                    if not isinstance(event.calls, tuple) or len(set(event.calls)) != len(event.calls):
                        raise MissingEvidence("Expected an ordered tuple of distinct calls")
                    for key in event.calls:
                        identity(key)
                    if type(event.final) is not bool or event.outcome not in ("completed", "failed", "cancelled"):
                        raise MissingEvidence("Invalid inference status")
                    if event.final and event.outcome != "completed":
                        raise MissingEvidence("Failed attempts cannot submit")
                    prev = self.ends.get(rid)
                    if prev and not prev.final and replace(prev, final=True) == event:
                        self.ends[rid] = event
                    else:
                        put(self.ends, rid, event)
                    kind = "end"
                else:
                    raise MissingEvidence("Unknown adapter event")
                start, end = self.starts.get(rid), self.ends.get(rid)
                if start and end and start.at_ns > end.at_ns:
                    raise MissingEvidence(f"Inverted inference interval {rid}")
                seen, previous = set(), None
                for i, c in sorted(self.calls.get(rid, {}).items()):
                    if c.call_id in seen:
                        raise MissingEvidence(f"Duplicate call identity in {rid}")
                    seen.add(c.call_id)
                    if start and c.at_ns < start.at_ns:
                        raise MissingEvidence(f"Call before request {rid}")
                    if previous is not None and c.at_ns < previous:
                        raise MissingEvidence(f"Call emission reversed source order in {rid}")
                    previous = c.at_ns
                    if end and (c.at_ns > end.at_ns or i >= len(end.calls) or c.call_id != end.calls[i]):
                        raise MissingEvidence(f"Call disagrees with sealed request {rid}")
                self._record(kind, **asdict(event))
            except Exception as exc:
                self.fail(exc)
                raise

    def bind(self, call_id, rpc_id, sent_ns, *, request_id=None):
        with self.condition:
            try:
                if request_id is not None:
                    identity(request_id)
                put(self.bindings, rpc(rpc_id), (request_id, identity(call_id), ns(sent_ns)))
                self._record("bind", request_id=request_id, call_id=call_id, rpc_id=rpc_id, sent_ns=sent_ns)
            except Exception as exc:
                self.fail(exc)
                raise

    def delivered(self, call_id, at_ns, *, request_id=None):
        with self.condition:
            try:
                if request_id is not None:
                    identity(request_id)
                put(self.deliveries, (request_id, identity(call_id)), ns(at_ns))
                self._record("delivered", request_id=request_id, call_id=call_id, at_ns=at_ns)
            except Exception as exc:
                self.fail(exc)
                raise

    def observe_rpc(self, meta, rpc_id, at_ns):
        """An authenticated stdio ingress. Do not infer identity from a tool or its arguments."""
        with self.condition:
            if rpc(rpc_id) in self.ingress:
                raise MissingEvidence(f"Reused robot RPC identity {rpc_id!r}")
            self.ingress[rpc_id] = ns(at_ns)
            self._record("ingress", rpc_id=rpc_id, at_ns=at_ns)
            key = getattr(self.harness, "mcp_id_key", None)
            if key:
                if key not in meta:
                    raise MissingEvidence(f"Missing MCP correlation key {key}")
                existing = self.bindings.get(rpc_id)
                if existing is None:
                    self.bind(identity(meta[key]), rpc_id, at_ns)
                elif existing[1] != meta[key]:
                    raise MissingEvidence("Client and MCP identities disagree")
            observe = getattr(self.harness, "observe_rpc", None)
            if observe:
                observe(meta, rpc_id, at_ns)

    def mark_returned(self, rpc_id):
        with self.condition:
            self.returned[rpc_id] = time.monotonic_ns()
            self._record("returned", rpc_id=rpc_id, at_ns=self.returned[rpc_id])

    def read_probe(self, path, *, journal=False):
        """Read each complete record once, retaining an unfinished last line for the next poll."""
        path = Path(path)
        with self.condition:
            try:
                source = self.probe_source(path)
                if path not in self._offsets and not source.exists():
                    return
                for pos, line in appended(source, self._offsets.get(path, 0)):
                    self._pending.discard(path)
                    if not line.endswith(b"\n"):
                        self._pending.add(path)
                        break
                    data = json.loads(line)
                    kind = data.pop("kind")
                    if journal:
                        ns(data.pop("recorded_ns"))
                    if kind == "end":
                        if not isinstance(data["calls"], list):
                            raise MissingEvidence("Expected an array of call IDs")
                        data["calls"] = tuple(data["calls"])
                    if kind in EVENTS:
                        self.emit(EVENTS[kind](**data))
                    elif kind == "bind":
                        self.bind(**data)
                    elif kind == "delivered":
                        self.delivered(**data)
                    elif journal and kind in ("ingress", "returned"):
                        rows = self.ingress if kind == "ingress" else self.returned
                        put(rows, rpc(data["rpc_id"]), ns(data["at_ns"]))
                    elif kind == "error":
                        raise MissingEvidence(data["reason"])
                    else:
                        raise MissingEvidence(f"Unknown adapter record {kind!r}")
                    self._offsets[path] = pos
            except Exception as exc:
                self.fail(exc)
                raise MissingEvidence(f"Invalid {path.name}: {exc}") from exc

    def probe_source(self, path):
        return self._buffers.get(path, path)

    def refresh(self, final=False):
        with self.condition:
            if self._error:
                raise MissingEvidence(self._error)
            collect = getattr(getattr(self, "harness", None), "collect_evidence", None)
            if collect:
                collect()
            if self._error:
                raise MissingEvidence(self._error)
            if final and self._pending:
                raise MissingEvidence("Truncated adapter probe at end of session")

    def ordered(self):
        rows = sorted(self.starts.values(), key=lambda event: event.at_ns)
        for left, right in zip(rows, rows[1:]):
            end = self.ends.get(left.request_id)
            if left.at_ns == right.at_ns or (end and (end.at_ns > right.at_ns or end.final)):
                raise MissingEvidence("Overlapping or ambiguous foreground attempts")
        return rows

    def adapter_requests(self):
        for start in self.ordered():
            rid = start.request_id
            end = self.ends.get(rid)
            yield ModelRequest(rid, start.at_ns, end.at_ns if end else None,
                               model=self.harness.model, status=end.outcome if end else "partial",
                               timing_source="adapter.v1")
