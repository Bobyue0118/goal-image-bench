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
