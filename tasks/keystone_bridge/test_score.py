"""Replay checks. Pass a completed reference-1 or reference-2 directory."""

import json
import sys
from copy import deepcopy
from pathlib import Path

from scipy.spatial.transform import Rotation
from score import HAUNCHES, SEATS, TURN, score

from gib.validation.scoring import Record


class Frames(list):
    @property
    def last(self):
        return self[-1]


def exchange(rows, pair):
    rename = dict(zip(pair, reversed(pair), strict=True))
    for row in rows:
        poses = row["poses"]
        a, b = pair
        poses[a], poses[b] = poses[b], poses[a]
        for k in pair:
            r = Rotation.from_quat(poses[k][3:]) * TURN
            poses[k][3:] = r.as_quat().tolist()
        for contact in row["contacts"]:
            contact["bodies"] = [rename.get(k, k) for k in contact["bodies"]]


def check(run):
    goals = json.loads((run / "goals.json").read_text())
    frames = Frames(Record(run))
    assert score(frames, goals)["progress"] == 1
    pre = Frames(row for row in frames if row["step"] <= 4)
    incomplete = score(pre, goals)
    print("Still resting on the inverted packet", incomplete)
    assert 0 < incomplete["progress"] < 1
    assert incomplete["components"]["centering"] == 1
    assert incomplete["components"]["self_support"] == 0
    # From the start of the fifth command the key is already bearing on both sides.
    closed = Frames(row for row in frames if row["step"] >= 5)
    suffix = score(closed, goals)
    assert suffix["components"]["centering"] == 0
    assert suffix["progress"] == 0.85
    # One stone sits on its abutment while the other lies farther out on the same side.
    # In the model run this happened on both banks. Test both assignments for each bank.
    for seated, loose in (SEATS, SEATS[::-1]):
        side = -1 if seated == SEATS[0] else 1
        single = deepcopy(Frames(frames[:13]))
        for row in single:
            row["poses"][seated] = goals["crossing"][seated][:]
            row["poses"][loose][:2] = [side * 0.16, -0.20]
        assert score(single, goals)["progress"] == 0.07
        exchange(single, SEATS)
        assert score(single, goals)["progress"] == 0.07
    exchange(frames, HAUNCHES)
    assert score(frames, goals)["progress"] == 1
    exchange(frames, SEATS)
    assert score(frames, goals)["progress"] == 1
    # A still image of the final poses carries no evidence of using the boat as a form.
    end = Frames(frames[-13:])
    assert score(end, goals)["components"]["centering"] == 0
    # Keep the poses but remove the force path on one side.
    for row in end:
        row["contacts"] = [c for c in row["contacts"] if set(c["bodies"]) != {HAUNCHES[0], "keystone"}]
    assert score(end, goals)["components"]["self_support"] == 0


if __name__ == "__main__":
    check(Path(sys.argv[1]))
