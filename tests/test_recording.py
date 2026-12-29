"""Confirmed physics, rendering and video timing with a deterministic test world."""
import json
import unittest
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock
from types import SimpleNamespace

import av
import numpy as np
from simple_rua.environment import TaskSpec
from simple_rua.recording.capture import Recorder
from simple_rua.recording.driver import TargetDriver
from simple_rua.recording.host import frame_events
from simple_rua.recording.stream import WAIT, Boundary
from simple_rua.tools.bridge import Bridge


class World:
    def __init__(self):
        self.lock = Lock()
        self.tick = 0

    def advance(self):
        self.tick += 1

    def snapshot(self):
        return dict(tick=self.tick, step=0, moving=False, state={"tick": self.tick})


class Driver(TargetDriver):
    def open_runtime(self, stop):
        return nullcontext(World())


class RecordingTest(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.root = Path(tmp)
        for name in ("trace", "obs", "video"):
            (self.root / name).mkdir()
        self.stop = Event()
        self.log, self.scores = [], []
        start = np.zeros((64, 64, 3), dtype=np.uint8)
        spec = TaskSpec("recording", "test", {}, start, 30, metadata=dict(physics_hz=250, time_limit_s=1))
        env = SimpleNamespace(spec=spec, render_sample=lambda r: np.full_like(start, r["tick"]),
                              evaluate=lambda r, t: self.scores.append(r["tick"]), public_state=lambda s: s)
        self.target = 0
        source = SimpleNamespace(before=lambda *args: self.target, after=lambda *args: None,
                                 finish=lambda now: self.target)
        self.d = Driver(env, source)
        self.bridge = Bridge(self.root, self.d, lambda kind, **kw: self.log.append((kind, kw)),
                             shell=True, driver=self.d)
        self.rec = self.enterContext(Recorder(self.root, spec))
        self.server = SimpleNamespace()
        self.stream = self.d.stream(self.stop, self.server, self.rec, self.bridge)
        self.addCleanup(self.stream.close)
        self.rec.append(next(self.stream), self.bridge.publish)

    def finish(self):
        self.stop.set()
        self.assertEqual(list(self.stream), [])
        self.rec.finish("finished", 0)
        video = self.root / "video"
        rows = list(map(json.loads, (video / "frames.jsonl").read_text().splitlines()))
        previous = 0
        for r in rows:
            frame_events(r, previous, lambda *a, **kw: None)
            previous = r["tick"]
        self.assertEqual(self.scores, [r["tick"] for r in rows])
        with av.open(str(video / "scene.mp4")) as clip:
            images = list(clip.decode(video=0))
        self.assertEqual([f.pts for f in images], [r["pts_us"] for r in rows])
        for im, r in zip(images, rows, strict=True):
            self.assertAlmostEqual(float(im.to_ndarray(format="rgb24").mean()), r["tick"], delta=4)
        return images

    def test_only_confirmed_boundaries_publish_frames(self):
        for target, tick, frames in (
            (5_000_000, 1, 1),
            (33_333_333, 8, 1),
            (33_333_334, 8, 2),
            (200_000_000, 50, 7),
            (200_000_000, 50, 7),
        ):
            self.target = target
            self.bridge.call("clock", {})
            self.assertEqual((self.d.now, self.d.runtime.tick, self.rec.count), (target, tick, frames))
        self.assertEqual(self.bridge.latest.tick, 50)
        self.assertEqual(len(self.finish()), 7)

    def test_idle_polls_leave_physics_and_rendering_unchanged(self):
        rounds = 0

        def handle(timeout):
            nonlocal rounds
            rounds += 1
            self.assertLessEqual(rounds, 5)
            self.assertEqual((self.d.now, self.d.runtime.tick, self.rec.count), (0, 0, 1))
            self.assertEqual(self.scores, [0])
            self.assertEqual(self.d.read_clock()["elapsed_s"], 0)

        self.server.queue = []
        self.server.poll = handle
        self.d.source.streaming = True
        self.d.source.plan = lambda packet: Boundary("finish", self.d.clock.limit) if rounds == 5 else WAIT
        self.assertEqual(list(self.stream), [])
        self.assertTrue(self.d.timed_out)
        self.assertEqual(self.d.runtime.tick, 250)
        self.assertEqual(len(self.finish()), 31)

    def test_terminal_frame_between_exposures(self):
        self.target = 101_000_000
        self.assertEqual(len(self.finish()), 5)
        self.assertEqual(self.scores, [0, 8, 16, 25, 25])
