"""Offline scoring tests for the rolling target range."""

import unittest

import numpy as np
from layout import BUTTON, GOAL_TIME, TARGET_CENTRES, TARGET_NAME, target_pose
from scipy.spatial.transform import Rotation
from score import score


class Window(list):
    @property
    def last(self):
        return self[-1]


def pose(xyz, phase=0.0):
    return [*(np.asarray(xyz) / 1000), *Rotation.from_euler("y", phase).as_quat()]


def record(*, time_error_ms=0.0, centre_error_mm=0.0, wrong_target=False, held=False):
    target = TARGET_NAME if not wrong_target else "red"
    target_xyz = TARGET_CENTRES[target]
    impact_time = GOAL_TIME + time_error_ms / 1000
    impact_xyz = np.asarray(target_xyz, float) + [centre_error_mm, 0, 0]
    rows = []
    for i in range(16):
        seconds = impact_time - (15 - i) / 30
        poses = {
            "button": pose(BUTTON),
            "projectile": pose(impact_xyz),
            **{f"target_{name}": target_pose(name, seconds) for name in ("red", "gold", "blue")},
        }
        contacts = []
        if i == 0:
            contacts.append(
                {"bodies": ["button", "panda_panda_leftfinger"], "normal_N": 2.0, "xyz": [0, 0, 0]}
            )
        if i == 15:
            contacts.append(
                {
                    "bodies": ["projectile", "target_" + target],
                    "normal_N": 3.0,
                    "xyz": list(np.asarray(impact_xyz) / 1000),
                }
            )
        if held:
            contacts.append(
                {"bodies": ["button", "panda_panda_leftfinger"], "normal_N": 2.0, "xyz": [0, 0, 0]}
            )
        rows.append({"seconds": seconds, "poses": poses, "contacts": contacts})
    return Window(rows)


class TestRangeScore(unittest.TestCase):
    def test_exact_centre_at_time_scores_one(self):
        result = score(record(), {"goal": {}})
        self.assertEqual(result["progress"], 1.0)
        self.assertTrue(result["hit"])
        self.assertAlmostEqual(result["impact_error_ms"], 0.0, places=3)

    def test_timing_and_centre_tolerance_are_continuous(self):
        near = score(record(time_error_ms=25, centre_error_mm=8), {"goal": {}})
        far = score(record(time_error_ms=120, centre_error_mm=30), {"goal": {}})
        self.assertGreater(near["progress"], 0.0)
        self.assertLess(near["progress"], 1.0)
        self.assertEqual(far["progress"], 0.0)

    def test_wrong_target_and_held_button_earn_nothing(self):
        self.assertEqual(score(record(wrong_target=True), {"goal": {}})["progress"], 0.0)
        self.assertEqual(score(record(held=True), {"goal": {}})["progress"], 0.0)


if __name__ == "__main__":
    unittest.main()
