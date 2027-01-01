"""The button maps physical depth to a monotone spray velocity."""

import unittest

from layout import initial_speed


class TestLaunchCurve(unittest.TestCase):
    def test_depth_is_monotone_and_bounded(self):
        speeds = [initial_speed(depth) for depth in (0.0, 0.002, 0.006, 0.010, 0.014)]
        self.assertEqual(speeds, sorted(speeds))
        self.assertAlmostEqual(speeds[0], 0.0)
        self.assertGreater(speeds[2], 4.0)
        self.assertLessEqual(speeds[-1], 9.0)


if __name__ == "__main__":
    unittest.main()
