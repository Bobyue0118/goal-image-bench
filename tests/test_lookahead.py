"""Exercise speculative computation without any simulator or remote model."""
import json
import unittest
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock
from types import SimpleNamespace
from unittest.mock import patch

import av
import numpy as np
from simple_rua.environment import TaskSpec
from simple_rua.recording.capture import Recorder
from simple_rua.recording.driver import TargetDriver
from simple_rua.recording.host import frame_events
from simple_rua.tools.bridge import Bridge


class World:
    def __init__(self):
        self.lock = Lock()
        self.tick = 0
        self.job = None
        self.restores = []

    def is_idle(self):
        return self.job is None

    def advance(self, *, tentative=False):
        self.tick += 1
        return True

    def checkpoint(self):
        return self.tick

    def snapshot(self):
        return dict(tick=self.tick, step=0, moving=False, state={"tick": self.tick})

    def restore(self, tick):
        self.restores.append(tick)
        self.tick = tick


class Driver(TargetDriver):
    def open_controller(self, stop):
        return nullcontext(World())


class LookaheadTest(unittest.TestCase):
    def start(self, **options):
        tmp = self.enterContext(TemporaryDirectory())
        self.root = Path(tmp)
        for name in ("trace", "obs", "video"):
            (self.root / name).mkdir()
        self.stop = Event()
        self.log, self.scores = [], []
        start = np.zeros((64, 64, 3), dtype=np.uint8)
        spec = TaskSpec("lookahead", "test", {}, start, 30, metadata=dict(physics_hz=250, time_limit_s=1))
        env = SimpleNamespace(spec=spec, render_sample=lambda r: np.full_like(start, r["tick"]),
                              evaluate=lambda r, t: self.scores.append(r["tick"]), public_state=lambda s: s)
        self.target = 0
        self.poll = lambda now: None
        source = SimpleNamespace(before=lambda *args: self.target, after=lambda *args: None,
                                 finish=lambda now: self.target, poll=lambda now: self.poll(now))
        self.d = Driver(env, source, lookahead=True, **options)
        self.bridge = Bridge(self.root, self.d, lambda kind, **kw: self.log.append((kind, kw)),
                             shell=True, driver=self.d)
        self.rec = self.enterContext(Recorder(self.root, spec))
        self.server = SimpleNamespace()
        self.stream = self.d.stream(self.stop, self.server, self.rec, self.bridge)
        self.addCleanup(self.stream.close)
        self.rec.append(next(self.stream), self.bridge.publish)

    def speculate(self, ns):
        origin = self.d.now
        count = self.rec.count
        latest = self.bridge.latest
        self.d.released()
        a = self.d.ahead
        with patch("simple_rua.recording.lookahead.time") as host:
            host.monotonic_ns.return_value = a.start + ns
            while a.delay() == 0:
                a.advance()
                a._drain()
                if a.frames and a.frames[-1].packet is not None:
                    a.frames[-1].packet.result()
        self.assertLessEqual(a.now, origin + ns * 95 // 100)
        self.assertEqual(self.d.now, origin)
        self.assertEqual(self.rec.count, count)
        self.assertEqual(len(self.scores), count)
        self.assertIs(self.bridge.latest, latest)
        self.assertFalse(self.stop.is_set())
        return a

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

    def test_rollback_before_first_exposure_and_exact_boundary(self):
        self.start()
        self.speculate(20_000_000)
        self.target = 5_000_000
        self.bridge.call("clock", {})
        self.assertEqual(self.d.physics.tick, 1)
        self.speculate(600_000_000)
        self.target = 200_000_000
        self.bridge.call("clock", {})
        self.assertEqual(self.d.physics.restores, [0, 50])
        self.assertEqual(self.scores, [0, 8, 16, 25, 33, 41, 50])
        self.assertEqual(self.bridge.latest.tick, 50)
        # At T=200 ms the simultaneous exposure exists but is not yet available.
        self.assertEqual(self.bridge.call("observe", {})["data"]["state"]["tick"], 41)
        self.assertTrue(all(f.rgb is not None and int(f.rgb[0, 0, 0]) == f.tick for f in self.d.recent))
        self.speculate(600_000_000)
        self.target = 339_000_000
        self.bridge.call("clock", {})
        self.assertEqual(self.d.physics.tick, 84)
        self.speculate(300_000_000)
        self.target = 389_000_000
        images = self.finish()
        self.assertEqual(self.d.physics.tick, 97)
        self.assertTrue(all(images[i].key_frame for i in (7, 11, 12)))

    def test_opaque_renderer_never_sees_a_discarded_exposure(self):
        self.start(render_on_commit=True)
        rendered = []
        original = self.d.env.render_sample

        def render(row):
            rendered.append(row["tick"])
            return original(row)

        self.d.env.render_sample = render
        with patch.object(self.rec, "restart_encoder", side_effect=AssertionError):
            self.speculate(500_000_000)
            self.bridge.call("clock", {})
            self.assertEqual(rendered, [])
            future = self.speculate(500_000_000)
            self.assertTrue(all(f.rgb is None and f.packet is None for f in future.frames))
            self.target = 200_000_000
            self.bridge.call("clock", {})
            self.assertEqual(rendered, [8, 16, 25, 33, 41, 50])
            self.assertEqual(self.bridge.call("observe", {})["data"]["state"]["tick"], 41)
            self.speculate(110_000_000)
            self.target = 400_000_000
            self.assertEqual(len(self.finish()), 13)
        self.assertEqual(rendered, self.scores[1:])

    def test_renderer_history_uses_only_committed_exposures(self):
        self.start(render_history=4)
        self.d.env.reset_render_history = lambda: None
        rendered = []
        original = self.d.env.render_sample

        def render(row):
            rendered.append(row["tick"])
            return original(row)

        self.d.env.render_sample = render
        self.speculate(500_000_000)
        rendered.clear()
        self.target = 200_000_000
        self.bridge.call("clock", {})
        self.assertEqual(rendered, [0, 8, 16, 25, 33, 41, 50])
        self.assertEqual([r["tick"] for r in self.d.render_history], [25, 33, 41, 50])
        self.assertEqual([int(f.rgb[0, 0, 0]) for f in self.d.recent], [33, 41, 50])

        self.speculate(200_000_000)
        rendered.clear()
        self.bridge.call("clock", {})
        self.assertEqual(rendered, [25, 33, 41, 50])
        self.assertEqual(len(self.finish()), 7)

    def test_one_frame_cut_keeps_packets_and_rewinds_before_render_reset(self):
        self.start(render_history=7)
        resets = []
        self.d.env.reset_render_history = lambda: resets.append(self.d.physics.tick)
        a = self.speculate(250_000_000)
        self.assertEqual(len(a.frames), 7)
        with patch.object(self.rec, "stage", side_effect=AssertionError("retained video re-encoded")):
            self.target = 201_000_000
            self.bridge.call("clock", {})
        self.assertEqual(resets, [50])
        self.assertEqual(self.scores, [0, 8, 16, 25, 33, 41, 50])
        self.assertEqual([int(f.rgb[0, 0, 0]) for f in self.d.recent], [33, 41, 50])
        self.speculate(18_000_000)
        self.target = 205_000_000
        self.bridge.call("clock", {})
        self.assertEqual(self.d.physics.tick, 51)
        self.assertEqual(resets, [50])  # No speculative exposure after 201 ms.
        self.target = 251_000_000
        self.assertTrue(self.finish()[7].key_frame)

    def test_correct_prefix_and_speculative_deadline(self):
        self.start()
        self.speculate(275_000_000)
        self.target = 403_000_000
        self.bridge.call("clock", {})
        self.assertEqual(self.d.physics.tick, 100)
        self.speculate(2_000_000_000)
        self.target = 1_000_000_000
        self.assertIn("error", self.bridge.call("clock", {}))
        self.assertTrue(self.d.timed_out)
        self.assertFalse(self.d.physics.restores)
        self.assertEqual(len(self.finish()), 31)

    def test_equal_time_tool_and_final_discard(self):
        self.start()
        self.speculate(400_000_000)
        self.bridge.call("clock", {})
        self.assertEqual(self.d.physics.tick, 0)
        self.speculate(220_000_000)
        self.assertEqual(len(self.finish()), 1)
        self.assertEqual(self.scores, [0])

    def test_private_buffers_pause_without_advancing_or_exposing_time(self):
        self.start()
        from simple_rua.recording.lookahead import Lookahead
        with patch.object(Lookahead, "VIDEO_BYTES", 1):
            a = self.speculate(500_000_000)
            self.assertEqual(len(a.frames), 1)
            self.assertIsNone(a.delay())
        self.target = 115_000_000
        self.bridge.call("clock", {})
        with patch.object(Lookahead, "WINDOW_NS", 199_000_000):
            a = self.speculate(500_000_000)
            self.assertEqual(a.now, 312_000_000)
            self.assertIsNone(a.delay())
            self.assertEqual(sum(f.rgb is not None for f in a.frames), self.d.recent.maxlen)
        self.target = 400_000_000
        self.assertEqual(len(self.finish()), 13)

    def test_protection_waits_for_confirmation(self):
        self.start(render_history=7)
        world = self.d.physics
        hits = []
        def advance(*,tentative=False):
            world.tick += 1
            if world.tick == 25:
                if tentative:
                    return False
                hits.append(world.tick)
            return True
        world.advance = advance
        self.d.env.reset_render_history = lambda: None
        a = self.speculate(500_000_000)
        self.assertTrue(a.barrier)
        self.assertEqual(hits,[])
        self.target = 80_000_000
        self.bridge.call("clock", {})
        self.assertEqual(hits,[])
        self.assertEqual(world.tick,20)
        self.assertTrue(self.speculate(500_000_000).barrier)
        self.target = 100_000_000
        self.bridge.call("clock", {})
        self.assertEqual(hits,[25])
        self.assertEqual(world.tick,25)
        self.finish()
        self.assertEqual(hits,[25])

    def test_checkpoint_budget_halts_only_tentative_work(self):
        self.start()
        from simple_rua.recording.lookahead import Lookahead
        with patch.object(Lookahead,"STATE_BYTES",1):
            a=self.speculate(500_000_000)
            self.assertGreater(a.state_bytes,1)
            self.assertLessEqual(len(a.frames),1)
        self.target=100_000_000
        self.assertEqual(len(self.finish()),4)

    def test_server_prioritizes_ready_request_and_poll_confirms_deadline(self):
        self.start()
        d = self.d
        rounds = 0

        def handle():
            nonlocal rounds
            rounds += 1
            self.assertLess(rounds, 6)
            if rounds == 1:
                self.assertIsNone(d.ahead)
                self.bridge.call("clock", {})
                d.released()
            elif rounds == 2:
                self.assertAlmostEqual(self.server.timeout, .004 / .95)
                host.monotonic_ns.return_value += 5_000_000
            elif rounds == 3:
                self.assertEqual((d.now, d.physics.tick), (0, 1))
                self.target = 2_000_000
                self.bridge.call("clock", {})
                self.assertEqual(d.physics.tick, 0)
                d.released()
            else:
                host.monotonic_ns.return_value += 10_000_000

        self.server.handle_request = handle
        self.poll = lambda now: d.clock.limit if rounds == 5 else None
        with patch("simple_rua.recording.lookahead.time") as host:
            host.monotonic_ns.return_value = 300_000_000
            self.assertEqual(list(self.stream), [])
        self.assertTrue(d.timed_out)
        self.assertEqual(len(self.finish()), 31)
