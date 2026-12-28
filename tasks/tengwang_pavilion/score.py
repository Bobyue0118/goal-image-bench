"""Score each stable, released section of the pictured building."""

import numpy as np
from scipy.spatial.transform import Rotation

POINTS = dict(river=8, portico=8, west=12, east=12, gallery=16, balcony=16, attic=14, crown=14)
WALLS = ("river", "portico", "west", "east")
BELOW = dict(gallery=WALLS, balcony=("gallery",), attic=("balcony",), crown=("attic",))


def within(name, pose, goal):
    delta = np.array(pose[:3]) - goal[:3]
    rel = Rotation.from_quat(goal[3:]).inv() * Rotation.from_quat(pose[3:])
    if name == "crown":
        # The upturned fish and ridge mouldings are invariant under a half turn.
        angle = min(rel.magnitude(), (rel * Rotation.from_quat([0, 0, 1, 0])).magnitude())
    else:
        angle = rel.magnitude()
    return (
        np.linalg.norm(delta[:2]) <= 0.0045
        and abs(delta[2]) <= 0.0025
        and rel.as_matrix()[2, 2] >= np.cos(np.deg2rad(1.5))
        and angle <= np.deg2rad(4)
    )


def score(record, goals):
    final = record.last
    frames = [f for f in record if f["seconds"] >= final["seconds"] - 0.4]
    target = goals["pavilion"]
    settled = {name: final["seconds"] >= 0.4 for name in POINTS}
    for f in frames:
        touching = {n: set() for n in POINTS}
        for c in f["contacts"]:
            if c["normal_N"] > 0.005:
                a, b = c["bodies"]
                if a in touching:
                    touching[a].add(b)
                if b in touching:
                    touching[b].add(a)
        for name in POINTS:
            p = f["poses"][name]
            end = final["poses"][name]
            if (
                not within(name, p, target[name])
                or np.linalg.norm(np.subtract(p[:3], end[:3])) > 0.0008
                or abs(np.dot(p[3:], end[3:])) < np.cos(np.deg2rad(0.5))
                or any(k.startswith(("left_", "right_")) for k in touching[name])
                or not touching[name].intersection(BELOW.get(name, ("world",)))
            ):
                settled[name] = False
    earned = {n: v if settled[n] else 0 for n, v in POINTS.items()}
    return {"progress": sum(earned.values()) / 100, "points": earned}
