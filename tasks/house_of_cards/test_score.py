"""Contact, identity and release checks independent of the full Newton replay."""

import copy
import unittest

import layout as g
import numpy as np
from score import score

# Contacts on the mat, at all three ridges, across the span and under the upper feet.
LINKS = [(i, "world") for i in range(4)] + [
    (0, 1),
    (2, 3),
    (0, 4),
    (3, 4),
    (4, 5),
    (4, 6),
    (5, 6),
]


def poses(label):
    return {k: [*(p / 1000), *q.as_quat()] for k, (p, q) in g.poses(label).items()}


def sample(occupants=g.NAMES, links=LINKS):
    def name(i):
        return occupants[i] if isinstance(i, int) else i

    return {
        "poses": dict(zip(occupants, poses("goal").values(), strict=True)),
        "contacts": [{"bodies": [name(a), name(b)], "normal_N": 0.05} for a, b in links],
    }


def progress(frame):
    return score([frame] * 16, {"goal": poses("goal")})["progress"]


class ScoreTests(unittest.TestCase):
    def test_start_and_exact_goal(self):
        self.assertEqual(progress({"poses": poses("initial"), "contacts": []}), 0)
        self.assertEqual(progress(sample()), 1.0)

    def test_correctly_supported_subset(self):
        self.assertEqual(progress(sample(links=LINKS[:5])), 2 / 7)
        self.assertEqual(progress(sample(links=LINKS[:6])), 4 / 7)
        self.assertEqual(progress(sample(links=LINKS[:8])), 5 / 7)

    def test_wrong_rank_and_suit_in_a_supported_structure(self):
        swapped = list(g.NAMES)
        swapped[0], swapped[5] = swapped[5], swapped[0]
        self.assertEqual(progress(sample(swapped)), 5 / 7)

    def test_in_plane_half_turn_is_allowed_but_a_face_down_card_is_wrong(self):
        frame = sample()
        for axis, expected in (("z", 1), ("x", 5 / 7)):
            pose = frame["poses"][g.NAMES[6]]
            q = g.poses("goal")[g.NAMES[6]][1]
            pose[3:] = (q * g.R.from_euler(axis, np.pi)).as_quat()
            self.assertEqual(progress(frame), expected)

    def test_missing_load_or_robot_support(self):
        self.assertEqual(progress(sample(links=[])), 0)
        for edge in [(0, 4), (3, 4)]:
            self.assertEqual(progress(sample(links=[e for e in LINKS if e != edge])), 4 / 7)
        self.assertEqual(progress(sample(links=LINKS + [(6, "right_yam_tip_left")])), 5 / 7)
        self.assertEqual(progress(sample(links=LINKS + [(0, "left_yam_link4")])), 2 / 7)
        frame = sample()
        frame["contacts"][-1]["normal_N"] = 0.0
        self.assertEqual(progress(frame), 5 / 7)

    def test_chips_cannot_brace_the_house(self):
        self.assertEqual(progress(sample(links=LINKS + [(5, g.CHIPS[1])])), 5 / 7)
        self.assertEqual(progress(sample(links=LINKS + [(4, g.CHIPS[2])])), 4 / 7)
        self.assertEqual(progress(sample(links=LINKS + [(g.CHIPS[2], "world")])), 1)

    def test_terminal_contact_and_persistent_load(self):
        frame = sample()
        missing_top_ridge = sample(links=LINKS[:-1])
        goals = {"goal": poses("goal")}
        self.assertEqual(score([frame] * 15 + [missing_top_ridge], goals)["progress"], 5 / 7)
        self.assertEqual(score([missing_top_ridge] * 5 + [frame] * 11, goals)["progress"], 5 / 7)
        self.assertEqual(score([missing_top_ridge] * 4 + [frame] * 12, goals)["progress"], 1)

    def test_bridge_can_unload_a_ridge(self):
        # On the ideal centred layout Newton can split a small residual
        # compressive load across two contacts at a lower ridge.
        frame = sample()
        frame["contacts"][4]["normal_N"] = 6.8e-5
        self.assertEqual(progress(frame), 1.0)

    def test_transient_matches_do_not_count(self):
        frame = sample()
        goals = {"goal": poses("goal")}
        self.assertEqual(score([frame], goals)["progress"], 0)
        moving = copy.deepcopy(frame)
        moving["poses"][g.NAMES[6]][0] += 0.004
        self.assertEqual(score([moving] * 8 + [frame] * 8, goals)["progress"], 5 / 7)
        held = sample(links=LINKS + [(4, "right_yam_tip_right")])
        self.assertEqual(score([held] + [frame] * 15, goals)["progress"], 4 / 7)

    def test_wrong_location(self):
        frame = sample()
        frame["poses"][g.NAMES[5]][0] += 0.019
        self.assertEqual(progress(frame), 5 / 7)
