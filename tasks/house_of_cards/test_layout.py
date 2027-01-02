"""Physical and station invariants of the seven-card task."""

import tomllib
import unittest
from itertools import combinations
from pathlib import Path

import layout as g
import numpy as np
import reference
import scene


def vertices(part):
    return g.R.from_quat(part["xyzw"]).apply(part["mesh"].vertices) + part["xyz"]


class LayoutTests(unittest.TestCase):
    def test_dual_station_and_views(self):
        spec = tomllib.loads(Path(__file__).with_name("task.toml").read_text())
        self.assertEqual(spec["task"]["station"], "dual_yam")
        self.assertEqual(scene.setup("initial").camera, scene.setup("goal").camera)
        self.assertEqual(spec["images"]["goals"], ["goal", "from_left", "from_right"])
        goal = g.poses("goal")
        for label in spec["images"]["goals"][1:]:
            for name, (p, q) in g.poses(label).items():
                np.testing.assert_allclose(p, goal[name][0])
                np.testing.assert_allclose(q.as_matrix(), goal[name][1].as_matrix())

    def test_actual_size_in_visual_and_collider(self):
        objects = scene.setup("initial").objects
        for name in g.NAMES:
            self.assertFalse(objects[name]["fixed"])
            np.testing.assert_allclose(objects[name]["mesh"].extents * 1000, [88.9, 63.5, 0.325])
            np.testing.assert_allclose(objects[name]["box"] * 2, objects[name]["mesh"].extents)

    def test_playing_surface_covers_deal_and_clears_robot_bases(self):
        objects = scene.setup("initial").objects
        board = objects["felt"]
        np.testing.assert_allclose(board["box"] * 2, board["mesh"].extents)
        corners = vertices(board) * 1000
        low, high = corners.min(axis=0), corners.max(axis=0)
        self.assertAlmostEqual(low[2], 0)
        self.assertAlmostEqual(high[2], g.MAT)
        # A thin overlay can trap falling cards between its surface and the table.
        self.assertGreaterEqual(high[2] - low[2], 12)
        self.assertGreater(low[1], -264)  # Furthest edge of the standard YAM bases.
        for name in (*g.NAMES, *g.CHIPS):
            xy = vertices(objects[name])[:, :2] * 1000
            self.assertTrue(np.all((low[:2] < xy) & (xy < high[:2])), name)

    def test_unique_scattered_cards(self):
        start = g.poses("initial")
        self.assertEqual(len(start), 7)
        self.assertEqual(len(set(g.CARDS)), 7)
        self.assertTrue(all(rank.isdecimal() for rank, _ in g.CARDS))
        self.assertGreaterEqual(
            len({round(r.as_euler("xyz", degrees=True)[2]) for _, r in start.values()}), 6
        )
        for (a, _), (b, _) in combinations(start.values(), 2):
            self.assertGreater(np.linalg.norm(a[:2] - b[:2]), np.hypot(g.LENGTH, g.WIDTH))
        objects = scene.setup("initial").objects
        for i, (name, (p, r)) in enumerate(start.items()):
            self.assertGreater(r.apply([0, 0, 1])[2], 0.99)
            self.assertAlmostEqual(vertices(objects[name])[:, 2].min() * 1000, g.MAT)
            chip = objects[g.CHIPS[i]]
            self.assertFalse(chip["fixed"])
            self.assertAlmostEqual(vertices(chip)[:, 2].min() * 1000, g.MAT)
            # Exactly one edge of the disc touches the card's underside.
            disp = r.inv().apply(vertices(chip) * 1000 - p)
            self.assertAlmostEqual(disp[:, 2].max(), -g.THICKNESS / 2, places=6)

    def test_two_lower_pairs_and_one_upper_pair(self):
        objects = scene.setup("goal").objects
        self.assertEqual({k for k, v in objects.items() if v["fixed"]}, {"felt"})
        self.assertEqual(set(objects), {"felt", *g.NAMES, *g.CHIPS})
        self.assertEqual(len(g.BASE_LEGS), 4)
        self.assertEqual(len(g.TOP_LEGS), 2)
        heights = []
        for name in g.NAMES:
            z = vertices(objects[name])[:, 2]
            heights.append((z.min(), z.max()))
        for i in g.BASE_LEGS:
            self.assertAlmostEqual(heights[i][0], g.MAT / 1000)
            self.assertAlmostEqual(heights[i][1], heights[4][0])
        for i in g.TOP_LEGS:
            self.assertAlmostEqual(heights[i][0], heights[4][1])
        self.assertGreater(heights[5][1] - heights[0][0], 0.15)

    def test_synchronized_grasps(self):
        moves = list(reference.actions())
        self.assertEqual(len(moves), 4)
        for i, move in enumerate(moves):
            self.assertEqual(move["tool"], "move_j")
            points = np.array(move["points"])
            self.assertEqual(points.shape[1], 14)
            self.assertTrue(np.isfinite(points).all())
            openings = points[:, [6, 13]]
            self.assertTrue(np.all((openings >= 0) & (openings <= 1)))
            self.assertEqual(bool(np.any((openings < 0.7).all(axis=1))), i != 2)
            np.testing.assert_allclose(openings[-1], 1)
