"""One part of credit for each seated joint and each loaded ball."""

import numpy as np
from scipy.spatial.transform import Rotation


def pose(data):
    return np.array(data[:3]) * 1000, Rotation.from_quat(data[3:])


def seated(frame, goals):
    poses = frame["poses"]
    held = set()
    for contact in frame["contacts"]:
        a, b = contact["bodies"]
        if contact["normal_N"] > 0 and ("_yam_" in a or "_yam_" in b):
            held.update(key for key in (a, b) if key != "world")

    credit = set()
    row = np.array([[-117.0, 0, 0], [117.0, 0, 0]])
    pegs = row + pose(goals["frame0"])[0]
    below = "world"
    for i in range(6):
        key = f"frame{i}"
        center, rot = pose(poses[key])
        target, orientation = pose(goals[key])
        seats = center + rot.apply(row)
        if not held.intersection((key, below)) and (orientation.inv() * rot).magnitude() < np.deg2rad(6):
            error = rot.inv().apply(pegs - seats)
            offset = seats - (target + orientation.apply(row))
            for side, delta, drift in zip(("L", "R"), error, offset, strict=True):
                # Both sides are checked separately. A tilted frame can straddle just one pin.
                if (np.abs(delta) <= [3.0, 3.0, 1.1]).all() and (np.abs(drift) <= [8.0, 8.0, 4.0]).all():
                    credit.add(f"{key}_{side}")
        pegs = seats + rot.apply([0, 0, 22])
        below = key

    if {"frame0_L", "frame0_R"}.issubset(credit):
        center, rot = pose(poses["frame0"])
        for key in ("ball0", "ball1"):
            x, y, z = rot.inv().apply(pose(poses[key])[0] - center)
            # The balls may roll anywhere along the bottom pair of staves.
            if key not in held and abs(x) <= 77 and abs(y) < 4 and 27 < z < 35:
                credit.add(key)
    return credit


def score(record, goals):
    end = record.last["seconds"]
    kept = set()
    if end >= 0.4:
        samples = (seated(f, goals["rattle"]) for f in record if f["seconds"] >= end - 0.4)
        kept = set.intersection(*samples)
    return {
        "progress": len(kept) / 14,
        "seated": sorted(k for k in kept if k.startswith("frame")),
        "loaded": sorted(k for k in kept if k.startswith("ball")),
    }
