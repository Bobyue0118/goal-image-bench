"""Per-session permissions and online evidence for an audited evaluation."""
from collections import deque
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys

from simple_rua.recording.decisions import MissingEvidence

from .adapter import Synchronization
from .evidence import AdapterEvidence


def _memory_fd(name):
    if hasattr(os, "memfd_create"):
        return os.memfd_create(name)
    # Some Linux Python builds target a sysroot older than glibc 2.27.
    import ctypes
    create = ctypes.CDLL(None, use_errno=True).memfd_create
    create.argtypes = (ctypes.c_char_p, ctypes.c_uint)
    fd = create(os.fsencode(name), 1)  # MFD_CLOEXEC
    if fd < 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    return fd


class Evaluation(AdapterEvidence):
    """Collect native CLI evidence; never advance target time from an OTLP receipt."""

    def __init__(self, harness, *, fast=False, adapter_v1=True):
        if not harness.audited:
            raise ValueError("No audited tool policy for this harness")
        if fast and not harness.fast_tier:
            raise ValueError(f"{harness.name} does not support Fast service")
        if not (adapter_v1 and getattr(harness, "adapter_v1", False) and isinstance(harness, Synchronization)):
            raise ValueError(f"{harness.name} does not implement Harness Adapter v1")
        super().__init__()
        self.harness = harness
        harness.evaluation = self
        self.fast = fast
        self.trace = harness.out / "trace"
        self.buffers = ExitStack()
        if hasattr(harness, "stack"):
            harness.stack.callback(self.buffers.close)
        self.tools = ()
        self.allowed = ()
        self.active, self.intervals = {}, []
        self.violations = set()
        self.batches = deque()

    def probe_file(self, name):
        """Keep synchronous native markers off the filesystem during a measured attempt."""
        path = self.trace / name
        if sys.platform != "linux":
            path.touch(mode=0o600, exist_ok=False)
            return path
        return self.buffers.enter_context(self._buffer(path))

    @contextmanager
    def _buffer(self, path):
        with path.open("xb") as dest, os.fdopen(_memory_fd(path.name), "rb") as data:
            os.fchmod(data.fileno(), 0o600)
            # The CLI opens an independent file description, so polling a
            # marker cannot move its write cursor. Keep the logical name for replay.
            src = Path(f"/proc/{os.getpid()}/fd/{data.fileno()}")
            self._buffers[path] = src
            try:
                yield src
            finally:
                with self.lock:
                    data.seek(0)
                    shutil.copyfileobj(data, dest)
                    dest.flush()
                    self._buffers.pop(path)

    def prepare(self, opening):
        (self.trace / "adapter.json").write_text(json.dumps(dict(version=1, harness=self.harness.name)))
        launch = self.harness.prepare(replace(opening, prefer_single=False))
        self.tools = opening.tools
        return self.harness.configure_evaluation(launch)

    def receive(self, batch):
        with self.lock:
            self.batches.append(batch)

    def observe(self, event, stamp):
        """Native stdout timestamps come from the runner, independent of bridge IDs."""
        if event.get("type") in ("turn.failed", "error") or event.get("is_error") or event.get("event") == "error":
            self.failures.add("harness_error")
        self.harness.observe_evaluation(event, stamp)

    def check_tool(self, tool, prefix):
        if not tool or not tool.startswith(prefix) or tool[len(prefix):] not in self.tools:
            self.violations.add(str(tool))

    def native(self, tool, key, start, stamp):
        if tool not in self.allowed:
            self.violations.add(str(tool))
        elif start:
            self.active.setdefault(key, stamp)
        elif key in self.active:
            self.intervals.append((self.active.pop(key), stamp))
        else:
            self.failures.add("native_start_missing")

    def native_intervals(self):
        merged = []
        for a, b in sorted(self.intervals):
            if merged and a <= merged[-1][1]:
                a, prev = merged.pop()
                b = max(prev, b)
            merged.append((a, b))
        return tuple(merged)

    def requests(self, *, final=False):
        """A snapshot. Pending evidence never starts a host timeout."""
        with self.lock:
            self.refresh(final=final)
            rows = tuple(self.adapter_requests())
            if final and (not rows or any(r.end_ns is None for r in rows) or not self.ends[rows[-1].id].final):
                raise MissingEvidence("Incomplete adapter timeline")
            return rows

    def audit(self, *, timed_out=False):
        """Post-run audit after the CLI and OTLP receiver have drained."""
        self.buffers.close()
        try:
            self.refresh(final=True)
        finally:
            digest = sha256()
            with (self.trace / "adapter-events.jsonl").open("wb") as stream:
                for row in self._log:
                    line = (json.dumps(row, allow_nan=False) + "\n").encode()
                    stream.write(line)
                    digest.update(line)
        if self.active:
            self.failures.add("native_end_missing")
        receipts = self.harness.receipts(timed_out)
        tiers = {r["tier"] for r in receipts if r["tier"]}
        result = dict(harness=self.harness.name, portal=sorted(self.tools), native=list(self.allowed),
                      native_intervals=self.native_intervals(), violations=sorted(self.violations),
                      failures=sorted(self.failures), requested_tier="fast" if self.fast else None,
                      service_tier=next(iter(tiers)) if len(tiers) == 1 else None, receipts=receipts)
        result["adapter"] = dict(version=1, events_sha256=digest.hexdigest())
        (self.trace / "permissions.json").write_text(json.dumps(result, indent=2))
        return result
