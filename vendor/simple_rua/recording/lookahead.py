"""Tentative simulation while the owner thread waits for the next tool call."""
from dataclasses import dataclass, fields, is_dataclass
import sys
import time

from .target import NS, ceil_div


@dataclass
class Exposure:
    row: dict
    mono_ns: int
    wall_ns: int
    target_ns: int
    rgb: object = None
    packet: object = None
    checkpoint: object = None


def retained_bytes(value):
    """Conservative per-sample accounting. Include numpy views and flexible state."""
    if hasattr(value, "nbytes"):
        return max(sys.getsizeof(value), int(value.nbytes))
    size = sys.getsizeof(value)
    if isinstance(value, dict):
        return size + sum(retained_bytes(v) for v in value.values())
    if isinstance(value, (tuple, list)):
        return size + sum(retained_bytes(v) for v in value)
    if is_dataclass(value):
        return size + sum(retained_bytes(getattr(value, f.name)) for f in fields(value))
    return size


class Lookahead:
    """H paces private computation only. The decision source still owns T."""
    RATE = 95
    WINDOW_NS = 8 * NS
    VIDEO_BYTES = 32 << 20
    STATE_BYTES = 128 << 20

    def __init__(self, driver):
        self.driver = driver
        self.start = time.monotonic_ns()
        self.origin = self.now = driver.now
        self.checkpoint_ns = 0
        self.limit = min(driver.clock.limit, self.origin + self.WINDOW_NS)
        self.initial = None
        self.barrier = False
        self.steps = driver.steps.copy()
        self.frames = []
        self.counted = self.size = self.state_bytes = 0
        self.rendering = None

    def _checkpoint(self):
        start = time.monotonic_ns()
        point = self.driver.runtime.checkpoint()
        self.checkpoint_ns += time.monotonic_ns() - start
        return point

    def _stage(self, frame):
        d = self.driver
        d.render(frame)
        frame.packet = d.recorder.stage(frame.rgb, frame.target_ns, frame.row["host"])

    def _drain(self):
        if self.rendering is not None:
            self.rendering.result()
            self.rendering = None

    def _next(self):
        d = self.driver
        return (d.runtime.tick + 1) * d.period, d.camera.exposure(d.frame + len(self.frames))

    def delay(self):
        """Time to the next eligible tick or exposure. Yield to a queued request first."""
        if self.rendering is not None and self.rendering.done():
            self._drain()
        while self.counted < len(self.frames) - int(self.rendering is not None):
            packet = self.frames[self.counted].packet
            if not packet.done():
                break
            self.size += packet.result().size
            self.counted += 1
        tick, shot = self._next()
        next_ns = min(tick, shot)
        if (self.barrier or next_ns > self.limit or self.size >= self.VIDEO_BYTES
                or self.state_bytes >= self.STATE_BYTES):
            return None
        if shot <= tick and (self.rendering is not None or len(self.frames) - self.counted >= 2):
            # At most one render and two unfinished images. Keep servicing the socket.
            return .001
        due = self.start + ceil_div((next_ns - self.origin) * 100, self.RATE)
        return max(0, due - time.monotonic_ns()) / NS

    def advance(self):
        d = self.driver
        if self.initial is None:
            self.initial = self._checkpoint()
            self.state_bytes = retained_bytes(self.initial)
        tick, shot = self._next()
        self.now = min(tick, shot)
        if tick == self.now:
            if not d.advance_tick(self.steps, tentative=True):
                self.barrier = True
                return
        if shot == self.now:
            self._drain()
            frame = d.snapshot(shot, self.steps)
            self.steps = []
            frame.checkpoint = self._checkpoint()
            self.state_bytes += retained_bytes(frame.checkpoint) + retained_bytes(frame.row)
            self.frames.append(frame)
            if d.render_on_commit:
                # An opaque temporal renderer must never see an unconfirmed sample.
                self.counted += 1
                return
            self.rendering = d.renderer.submit(self._stage, frame)
            # One spare image lets a one-frame cut retain every original delivery packet.
            capacity = d.recent.maxlen + int(bool(d.render_history.maxlen))
            if len(self.frames) > capacity:
                self.frames[-capacity - 1].rgb = None

    def _restore_renderer(self):
        """Rebuild temporal filters from valid exposures in camera order."""
        d = self.driver
        d.env.reset_render_history()
        history = d.render_history.copy()
        # If an observation was evicted, regenerate the delivery tail after
        # warmup. Its new video must come from the same RGB as the observation.
        tail = self.frames[-d.recent.maxlen:]
        redo = len(tail) if any(f.rgb is None for f in tail) else 0
        stop = len(self.frames) - redo
        for frame in self.frames[max(0, stop - history.maxlen):stop]:
            history.append(frame.row)
        for row in history:
            d.env.render_sample(row)
        for frame in self.frames[stop:]:
            self._stage(frame)

    def resolve(self, end):
        """Commit a prefix once. Only the gap after the last good snapshot needs replay."""
        d = self.driver
        if self.initial is None:
            return
        self._drain()
        rgb_bytes = sum(f.rgb.nbytes for f in self.frames if f.rgb is not None)
        for frame in self.frames[self.counted:]:
            if frame.packet is not None:
                self.size += frame.packet.result().size
        keep = len(self.frames)
        while keep and self.frames[keep - 1].target_ns > end:
            keep -= 1
        discarded = len(self.frames) - keep
        if discarded:
            del self.frames[keep:]
            if not d.render_on_commit:
                # Sever video prediction across the cut before staging replacements.
                d.recorder.restart_encoder()
        rollback = self.barrier or self.now > end
        restore_ns = rebuild_ns = 0
        discarded_ticks = 0
        if rollback:
            checkpoint = self.frames[-1].checkpoint if keep else self.initial
            before = d.runtime.tick
            start = time.monotonic_ns()
            d.runtime.restore(checkpoint)
            restore_ns = time.monotonic_ns() - start
            discarded_ticks = before - d.runtime.tick
            if keep:
                d.steps = []
        else:
            d.steps = self.steps
        if discarded and d.render_history.maxlen:
            start = time.monotonic_ns()
            d.renderer.submit(self._restore_renderer).result()
            rebuild_ns = time.monotonic_ns() - start
        for i, frame in enumerate(self.frames):
            d.now = frame.target_ns
            if d.render_on_commit:
                d.render(frame)
            elif frame.rgb is None and i >= keep - d.recent.maxlen:
                # A deep rollback evicted this observation. Never send a lossy video decode.
                frame.rgb = d.env.render_sample(frame.row)
            d.recorder.append(d.evaluate(frame), d.bridge.publish, staged=frame.packet)
            # The recorder and recent observations now own any necessary pixels.
            frame.rgb = None
        self.frames.clear()
        self.initial = None
        if not rollback:
            d.now = self.now
        d.bridge.log("lookahead.commit", source="environment", tick=d.runtime.tick,
                     data=dict(start_ns=self.origin, ahead_ns=self.now, target_ns=end,
                               retained_ns=d.now, frames=keep, dropped=discarded, rollback=rollback,
                               safety_barrier=self.barrier, discarded_ticks=discarded_ticks,
                               checkpoint_ns=self.checkpoint_ns, restore_ns=restore_ns,
                               render_rebuild_ns=rebuild_ns, state_bytes=self.state_bytes,
                               encoded_bytes=self.size, rgb_bytes=rgb_bytes))
