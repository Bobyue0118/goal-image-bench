"""Exercise all three switches with the simulated Panda in Newton, without RTX."""

import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import warp as wp
from layout import LANES
from reference import point, travel
from score import error_ms

from gib.embodiments import resolve as station
from gib.registry import load
from gib.registry.author import invoke
from gib.registry.branch import resolve


class TestLatch(unittest.TestCase):
    def test_first_full_stroke_wins(self):
        task = load(Path(__file__).parent)
        with TemporaryDirectory() as root:
            folder = Path(root)
            resolve(task, folder)
            invoke(task, "scene", folder)
            # Load the runtime only after resolving the private Newton patch.
            from gib.runtime.session import Runtime

            events = []
            with wp.ScopedDevice("cpu"):
                ctrl = station(task.station).create_controller(
                    folder / "world", SimpleNamespace(send=events.append), threading.Event()
                )
            sim = Runtime(ctrl, rewindable=True, patched=True)
            initial = sim.snapshot()["poses"]

            def move(action, key="key_red"):
                depth = 0
                args = dict(action)
                args.pop("delay_s", None)
                job = sim.submit(args.pop("tool"), args)
                start = sim.tick
                while "result" not in job:
                    self.assertLess(sim.tick - start, 1000, "Motion failed to settle within four seconds")
                    sim.advance()
                    z = sim.snapshot()["poses"][key][2]
                    depth = max(depth, initial[key][2] - z)
                for _ in range(85):
                    sim.advance()
                return depth

            move(dict(tool="gripper", width=0.001))
            move(travel(point(0, 165), point(0, 113)))
            # A light touch must not consume the chance to stop red.
            probe = move(travel(point(0, 89), point(0, 113)))
            self.assertTrue(0 < probe < 0.006)
            self.assertAlmostEqual(sim.snapshot()["poses"]["key_red"][2], initial["key_red"][2], places=5)

            for i, lane in enumerate(LANES):
                with self.subTest(lane=lane):
                    if i:
                        move(travel(point(i, 113)))
                    key = "key_" + lane
                    stroke = travel(point(i, 82), point(i, 113))
                    self.assertGreaterEqual(move(stroke, key), 0.006)
                    first = sim.snapshot()["poses"]
                    saved = sim.checkpoint()
                    for _ in range(12):
                        sim.advance()
                    sim.restore(saved)
                    for _ in range(2):
                        depth = move(stroke, key)
                        current = sim.snapshot()["poses"]
                        self.assertAlmostEqual(error_ms(current, first, lane), 0, delta=0.05)
                        self.assertTrue(0.003 < depth < 0.006)
                        self.assertAlmostEqual(initial[key][2] - current[key][2], 0.003, places=5)
                        for other in LANES[i + 1 :]:
                            self.assertGreater(abs(error_ms(current, first, other)), 300)
            self.assertFalse(any(e.kind == "safety.trigger" for e in events))


if __name__ == "__main__":
    unittest.main()
