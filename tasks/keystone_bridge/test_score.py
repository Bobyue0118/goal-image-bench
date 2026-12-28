"""Check a physical reference and perturb copies of its support and placement evidence."""

import json
import sys
from collections import deque
from copy import deepcopy
from itertools import islice
from math import isclose
from pathlib import Path

from scipy.spatial.transform import Rotation
from score import HAUNCHES, PAIRS, PIERS, RAMPS, REVERSIBLE, SPRINGERS, centering, closes_arch, loads, score

from gib.validation.scoring import Record

TURN = Rotation.from_euler("z", 180, degrees=True)


def turn(rows, names):
    for row in rows:
        for k in names:
            p = row["poses"][k]
            p[3:] = (Rotation.from_quat(p[3:]) * TURN).as_quat().tolist()


def exchange(rows, pair, rotate=True):
    a, b = pair
    for row in rows:
        poses = row["poses"]
        poses[a], poses[b] = poses[b], poses[a]
        for c in row["contacts"]:
            c["bodies"] = [{a: b, b: a}.get(k, k) for k in c["bodies"]]
    if rotate:
        turn(rows, pair)


def move_bridge(rows):
    r = Rotation.from_euler("z", 57, degrees=True)
    for row in rows:
        for p in row["poses"].values():
            p[:3] = (r.apply(p[:3]) + [0.079, -0.038, 0]).tolist()
            p[3:] = (r * Rotation.from_quat(p[3:])).as_quat().tolist()
        for c in row["contacts"]:
            c["xyz"] = (r.apply(c["xyz"]) + [0.079, -0.038, 0]).tolist()


def remove(rows, first, second):
    for f in rows:
        f["contacts"] = [c for c in f["contacts"] if set(c["bodies"]) != {first, second}]


def check(run):
    goals = json.loads((run / "goals.json").read_text())
    frames = Record(run)
    opening = list(islice(frames, 16))
    assert len(opening[-1]["poses"]) == 15
    assert isclose(opening[-1]["seconds"], 0.5)
    assert all("world" in c["bodies"] for f in opening for c in f["contacts"])
    contacts, _ = loads(opening[-1])
    assert all((name, "world") in contacts for name in opening[-1]["poses"])
    assert score(opening, goals)["progress"] == 0
    assert score(frames, goals)["progress"] == 1

    # Extract small windows from the replay so the tests do not store the whole recording in memory.
    form = []
    closure = None
    end = deque(maxlen=13)
    for index, frame in enumerate(frames):
        end.append(frame)
        if closure is not None:
            continue
        contacts, held = loads(frame)
        if closes_arch(frame["poses"], goals["crossing"], contacts):
            closure = frame
            boundary = index
        elif len(form) < 10:
            if min(centering(frame["poses"], goals["centering"], contacts, held)) == 1:
                form.append(frame)
            else:
                form.clear()
    assert closure and len(form) == 10
    end = list(end)

    def test(label, rows, expected):
        result = score(rows, goals)
        print(label, result["progress"])
        assert isclose(result["progress"], expected, abs_tol=1e-9), (label, result)

    prefix = score(islice(frames, boundary), goals)
    print("Before closure", prefix["progress"])
    assert 0 < prefix["progress"] < 1 and prefix["components"]["centering"] == 1
    test("Actual suffix starting at closure", islice(frames, boundary, None), 0.85)
    test("Two unmodified intervals", form + end, 1)
    test("No temporary support", end, 0.85)
    test("Only nine samples of support", form[1:] + end, 0.85)
    loose = deepcopy(frames.first)
    loose["contacts"].extend(c for c in closure["contacts"] if "keystone" in c["bodies"])
    test("An early bump on the bench", [loose, *form, *end], 1)
    misplaced = deepcopy(closure)
    misplaced["poses"]["keystone"][1] += 0.05
    test("Contact without a seated key", [misplaced, *form, *end], 1)
    early = deepcopy(form)
    for f in early:
        f["poses"]["keystone"] = closure["poses"]["keystone"]
        f["contacts"] = [c for c in f["contacts"] if "keystone" not in c["bodies"]]
        f["contacts"].extend(c for c in closure["contacts"] if "keystone" in c["bodies"])
    test("Both sides already bearing on the key", early + end, 0.85)
    test("Key contact then reopening", [closure, *form, *end], 0.85)
    side = deepcopy(form)
    remove(side, "packet", HAUNCHES[0])
    test("One inner stone on the boat", side + end, 0.95)
    rows = deepcopy(form + end)
    move_bridge(rows)
    test("Translation and yaw", rows, 1)
    for pair in PAIRS:
        rows = deepcopy(form + end)
        exchange(rows, pair, rotate=pair[0] not in REVERSIBLE)
        test(f"Exchanged {pair[0]}", rows, 1)
    rows = deepcopy(form + end)
    turn(rows, REVERSIBLE)
    test("Local half-turns", rows, 1)
    rows = deepcopy(end)
    exchange(rows, RAMPS, rotate=False)
    test("Both ramps face the wrong way", form + rows, 0.94)
    rows = deepcopy(end)
    turn(rows, ("packet",))
    test("Boat facing backwards", form + rows, 0.89)

    for a, b, expected in [
        (PIERS[0], "world", 0.82),
        (RAMPS[0], PIERS[0], 0.97),
        ("west_seat", PIERS[0], 0.82),
        ("west_springer", "west_seat", 0.81),
        ("keystone", HAUNCHES[0], 0.81),
        ("packet", "canal", 0.89),
    ]:
        rows = deepcopy(end)
        remove(rows, a, b)
        test(f"No load between {a} and {b}", form + rows, expected)

    rows = deepcopy(end)
    rows[0]["contacts"].append(dict(bodies=["left_yam_tip_left", "west_seat"], normal_N=1.0))
    test("Seat held in the settling window", form + rows, 0.78)
    rows = deepcopy(end)
    rows[0]["poses"]["coupe"][0] += 0.002
    test("Car still moving", form + rows, 0.89)
    for seated, loose in (SPRINGERS, SPRINGERS[::-1]):
        rows = deepcopy(end)
        for row in rows:
            row["poses"][loose][:2] = [row["poses"][seated][0], -0.21]
        for _ in range(2):
            assert score(rows, goals)["components"]["springers"] == 0.5
            exchange(rows, SPRINGERS)


if __name__ == "__main__":
    check(Path(sys.argv[1]))
