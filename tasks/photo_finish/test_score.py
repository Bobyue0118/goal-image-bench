"""Offline edge cases. Run with python tasks/photo_finish/test_score.py."""

import unittest
from copy import deepcopy

from layout import FINISH, LANES, orientation
from score import score


class Window(list):
    @property
    def last(self):
        return self[-1]


def reading(offset=0):
    poses = {}
    for lane, seconds in zip(LANES, FINISH, strict=True):
        poses["key_" + lane] = [0, 0, 0.071, 0, 0, 0, 1]
        for prefix, period in (("sweep_", 1), ("seconds_", 30)):
            t = seconds + (offset / 1000 if lane == "red" else 0)
            poses[prefix + lane] = [0, 0, 0.15, *orientation(t, period)]
    return poses


def result(offset=0):
    contact = [dict(bodies=["key_" + k, "panda_panda_leftfinger"], normal_N=4) for k in LANES]
    return Window(
        dict(seconds=i / 30, poses=reading(offset), contacts=contact if i == 0 else []) for i in range(13)
    )


class TestFinish(unittest.TestCase):
    def red(self, record):
        return score(record, {"finish": reading()})["channels"]["red"]

    def test_inclusive_window(self):
        for ms in (-11, -10.01, -10, -9, 0, 9, 10, 10.01, 11):
            channel = self.red(result(ms))
            self.assertEqual(channel["error_ms"], ms)
            self.assertEqual(channel["credit"] == 1, abs(ms) <= 10)

    def test_whole_seconds_and_wrap(self):
        for ms in (-1000, 1000):
            self.assertEqual(self.red(result(ms))["credit"], 0.1)
        self.assertEqual(self.red(result(29995))["error_ms"], -5)
        self.assertEqual(self.red(result(-29995))["error_ms"], 5)
        self.assertGreater(self.red(result(30))["credit"], self.red(result(300))["credit"])

    def test_equivalent_quaternions(self):
        frames = result()
        for row in frames:
            for name in ("sweep_red", "seconds_red"):
                p = row["poses"][name]
                p[3:] = [-v for v in p[3:]]
        self.assertEqual(score(frames, {"finish": reading()})["progress"], 1.0)

    def test_release_and_press(self):
        frames = result()
        frames[-1]["contacts"] = deepcopy(frames[0]["contacts"])
        self.assertEqual(self.red(frames)["credit"], 0)
        frames[-1]["contacts"][0]["normal_N"] = 0
        self.assertEqual(self.red(frames)["credit"], 1)
        frames[0]["contacts"] = []
        self.assertEqual(self.red(frames)["credit"], 0)

    def test_independent_channels_and_press_order(self):
        frames = result()
        red, gold, blue = frames[0]["contacts"]
        blue["bodies"].reverse()
        for i, contact in enumerate((blue, red, gold)):
            frames[i]["contacts"] = [contact]
        self.assertEqual(score(frames, {"finish": reading()})["progress"], 1.0)
        frames[1]["contacts"].clear()
        self.assertEqual(score(frames, {"finish": reading()})["progress"], 2 / 3)
        frames[2]["contacts"].clear()
        self.assertEqual(score(frames, {"finish": reading()})["progress"], 1 / 3)

    def test_short_hold_and_displaced_axle(self):
        frames = result()
        self.assertEqual(self.red(Window(frames[:7]))["credit"], 0)
        for frame in frames:
            frame["poses"]["sweep_red"][0] += 0.001
        self.assertEqual(self.red(frames)["credit"], 0)

    def test_flyby_unlatched_and_mismatched_gear(self):
        frames = result()
        frames[-2]["poses"] = reading(-33)
        self.assertEqual(self.red(frames)["credit"], 0)
        frames = result()
        frames[-1]["poses"]["key_red"][2] += 0.003
        self.assertEqual(self.red(frames)["credit"], 0)
        frames = result()
        for row in frames:
            row["poses"]["seconds_red"] = reading(90)["seconds_red"]
        self.assertEqual(self.red(frames)["credit"], 0)


if __name__ == "__main__":
    unittest.main()
