"""Opt-in test against real Isaac Sim RTX. Exercise the first exposure after a cut."""

import os
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import numpy as np

from gib.sdk import Camera, Scene
from gib.stations.camera import external


@unittest.skipUnless(os.environ.get("GIB_TEST_ISAAC") == "1", "requires an RTX GPU and Isaac Sim")
class IsaacTest(unittest.TestCase):
    def test_calibrated_rewind(self):
        from gib.runtime.build import compile_scene, renderer

        def scene(sign):
            s = Scene()
            s.box("marker", (0.05, 0.05, 0.005), xyz=(0.15, -0.2, 0.003), mass=0.1, color=(0.05, 0.93, 0.09))
            points = [[0.02 * i, sign * 0.1, 0.012] for i in range(-6, 7)]
            s.rope("rope", points, radius=0.008, node_mass=0.002, color=(28, 45, 210))
            nodes = [[sign * 0.15 + x, y, 0.004] for x in (-0.04, 0.04) for y in (-0.04, 0.04)]
            s.cloth("panel", nodes, [[0, 2, 3], [0, 3, 1]], color=(210, 15, 15))
            return s

        root = Path(self.enterContext(tempfile.TemporaryDirectory())) / "world"
        layouts = compile_scene(root, "dual_yam", {"initial": scene(1), "goal": scene(-1)})
        camera = Camera((0, 0, 1.2055), (0, 0, 0), up=(0, 1, 0), fx=900, fy=600, cx=605, cy=327)
        cal = external("dual_yam", camera)
        with closing(renderer(root, "dual_yam")) as sensor:
            for label, sign, settle in (("initial", 1, True), ("goal", -1, True), ("initial", 1, False)):
                world = sensor.world
                world.place(world.meta["home"], layouts[label])
                if not settle:
                    sensor.reset_history()
                rgb = sensor.rgb(cal, settle=settle)
                self.assertEqual(rgb.shape, (1080, 1280, 3))
                # Both locations must show bare wood again. Centroids alone miss faint ghosts.
                if label == "initial":
                    empty = [rgb[310:341, 469:518].mean((0, 1)), rgb[375:380, 530:678].mean((0, 1))]
                    if settle:
                        original = empty
                    else:
                        np.testing.assert_allclose(empty, original, atol=8)
                r, g, b = rgb[:720].astype(float).transpose(2, 0, 1)
                y, x = np.where((g > 2 * r) & (g > 2 * b) & (g > 60))
                np.testing.assert_allclose([x.mean() + 0.5, y.mean() + 0.5], [717.5, 427], atol=2)
                self.assertAlmostEqual(
                    np.median(np.where((b > 2 * r) & (b > 1.8 * g) & (b > 60))[0]), 327 - sign * 50, delta=3
                )
                self.assertAlmostEqual(
                    np.median(np.where((r > 3 * g) & (r > 3 * b) & (r > 70))[1]), 605 + sign * 112, delta=3
                )

    def test_serial_and_partial_commit(self):
        """Cut a live RTX exposure stream, then trigger protection in the retained world."""
        import json
        import threading
        from concurrent.futures import ThreadPoolExecutor
        from types import SimpleNamespace
        from unittest.mock import patch

        from simple_rua.recording.capture import Recorder

        from gib.evaluator.episode import Driver, Episode
        from gib.evaluator.ledger import finalize
        from gib.runtime.build import compile_scene, renderer
        from gib.validation.views import Prepared

        for station in ("franka", "dual_yam"):
            with self.subTest(station=station):
                root = Path(self.enterContext(tempfile.TemporaryDirectory()))
                scene = Scene(solver_substeps=2)
                scene.box("block", (0.03, 0.03, 0.03), xyz=(0.05, 0, 0.065), mass=0.05)
                scene.rope("cord", [[x * 0.015, 0.12, 0.05] for x in range(6)], radius=0.004, node_mass=0.002)
                scene.cloth(
                    "panel",
                    [[x, y, 0.065] for x in (-0.11, -0.07) for y in (-0.02, 0.02)],
                    [[0, 2, 3], [0, 3, 1]],
                )
                layouts = compile_scene(root / "world", station, {"initial": scene, "target": scene})
                task = SimpleNamespace(
                    station=station,
                    goals=("target",),
                    time_limit_s=3,
                    budget_ns=60_000_000,
                    id="test",
                    branch=None,
                )
                cal = external(station, None)
                with closing(renderer(root / "world", station)) as sensor:
                    sensor.world.place(sensor.world.meta["home"], layouts["initial"])
                    start = sensor.rgb(cal, settle=True)
                    p = Prepared(
                        task,
                        root / "world",
                        layouts,
                        dict(initial=cal, target=cal),
                        sensor,
                        dict(initial=start, target=start),
                        "",
                    )
                    for trial in ("serial", "cut"):
                        run = root / trial
                        (run / "video").mkdir(parents=True)
                        (run / "trace").mkdir()
                        events, session = [], []
                        invocation = dict(task="test", goals=[], tools=[], robot={}, instruction="")
                        (run / "trace/invocation.json").write_text(json.dumps(invocation))

                        def log(kind, **fields):
                            session.append(json.dumps(dict(event=kind, **fields)))
                            if kind.startswith("safety."):
                                events.append((kind, fields["data"]))

                        stop = threading.Event()
                        with (run / "frames.jsonl").open("w") as trace, ThreadPoolExecutor(1) as worker:
                            env = Episode(p, trace)
                            d = Driver(env, None, lookahead=trial == "cut")
                            d.stop = stop
                            d.bridge = SimpleNamespace(publish=lambda frame: None, log=log)
                            with (
                                d.open_runtime(stop) as d.runtime,
                                Recorder(run, env.spec) as d.recorder,
                                patch.object(sensor, "reset_history", wraps=sensor.reset_history) as reset,
                            ):
                                d.renderer = worker
                                d.recorder.append(d.sample(), d.bridge.publish)
                                if trial == "cut":
                                    d.released()
                                    a = d.ahead
                                    a.start -= 10**9
                                    while len(a.frames) < 8:
                                        a.advance()
                                        a._drain()
                                d.until(120_000_000)
                                self.assertEqual(reset.call_count, int(trial == "cut"))
                                c = d.runtime.controller
                                with patch.object(
                                    c, "wrist_forces", return_value=np.full(len(c.wrists), 51.0)
                                ):
                                    d.until(124_000_000)
                                d.until(500_000_000)
                                self.assertEqual(reset.call_count, int(trial == "cut"))
                                self.assertEqual([k for k, _ in events], ["safety.trigger", "safety.end"])
                                d.recorder.finish("finished", 0)
                        (run / "trace/session.jsonl").write_text("\n".join(session))
                        finalize(run, 0)
                        perf = json.loads((run / "performance.json").read_text())
                        self.assertEqual(perf["protections"], 1)
                        self.assertEqual(perf["kept"], 3 if trial == "cut" else 0)
                        self.assertEqual(perf["dropped"], 5 if trial == "cut" else 0)
                        for key in ("discarded_ticks", "checkpoint_ns", "restore_ns", "render_rebuild_ns"):
                            self.assertEqual(perf[key] > 0, trial == "cut")
                        with (run / "video/frames.jsonl").open() as f:
                            frames = list(map(json.loads, f))
                        pts = [r["pts_us"] for r in frames]
                        self.assertEqual(
                            perf["committed_encode_ns"],
                            sum(
                                h["encode_end_ns"]
                                - h["encode_start_ns"]
                                + h.get("stage_end_ns", 0)
                                - h.get("stage_start_ns", 0)
                                for h in (frame["host"] for frame in frames)
                            ),
                        )
                        rows = (run / "frames.jsonl").read_bytes()
                        if trial == "serial":
                            expected = rows, events, pts
                        else:
                            self.assertEqual((rows, events, pts), expected)
