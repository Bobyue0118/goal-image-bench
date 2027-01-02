"""Credit each correctly identified card in a released, load-bearing structure."""

from collections import deque

import layout as g
import numpy as np

WINDOW = 16  # About half a second of exposure samples.
POSITION_M = 0.008
ANGLE_DEG = 8
DRIFT_M = 0.0025
DRIFT_DEG = 2.5


def occupants(tail, goal, touched):
    """Match slots by pose first, so a wrong rank only loses its own point."""
    targets = np.array([goal[n] for n in g.NAMES])
    rotations = g.R.from_quat(targets[:, 3:])
    reversed_ends = rotations * g.R.from_euler("z", 180, degrees=True)
    found = [None] * len(g.NAMES)
    for name in g.NAMES:
        if name in touched or any(name not in f["poses"] for f in tail):
            continue
        poses = np.array([frame["poses"][name] for frame in tail])
        xyz, q = poses[:, :3], g.R.from_quat(poses[:, 3:])
        if np.linalg.norm(xyz - xyz[-1], axis=1).max() > DRIFT_M:
            continue
        if (q[-1].inv() * q).magnitude().max() > np.deg2rad(DRIFT_DEG):
            continue
        # The targets are more than two position tolerances apart.
        distances = np.linalg.norm(targets[:, :3] - xyz[-1], axis=1)
        i = int(distances.argmin())
        if distances[i] > POSITION_M:
            continue
        error = min((r[i].inv() * q[-1]).magnitude() for r in (rotations, reversed_ends))
        if error <= np.deg2rad(ANGLE_DEG):
            found[i] = name
    return found


def score(record, goals):
    tail = list(deque(record, maxlen=WINDOW))
    empty = {"progress": 0.0, "cards_placed": 0, "credited": []}
    if len(tail) < WINDOW:
        return empty

    touched = set()
    loads = []
    for frame in tail:
        links = set()
        for c in frame["contacts"]:
            if c["normal_N"] <= 0:
                continue
            a, b = c["bodies"]
            if any(n != "world" and n not in g.NAMES for n in (a, b)):
                touched.update((a, b))
            else:
                links.add(frozenset((a, b)))
        loads.append(links)
    slot = occupants(tail, goals["goal"], touched)

    def supported(i, *supports):
        edges = {frozenset((slot[i], "world" if j == "world" else slot[j])) for j in supports}
        # Allow a ridge load to switch between its two edges as the bodies settle.
        return bool(edges & loads[-1]) and sum(bool(edges & links) for links in loads) >= 12

    def standing(a, b, floor):
        return supported(a, floor) and supported(b, floor) and supported(a, b)

    left = standing(0, 1, "world")
    right = standing(2, 3, "world")
    span = left and right and supported(4, 0, 1) and supported(4, 2, 3)
    top = span and standing(5, 6, 4)
    structure = [left, left, right, right, span, top, top]
    credited = [name for i, name in enumerate(g.NAMES) if structure[i] and slot[i] == name]
    count = len(credited)
    return {"progress": count / len(g.NAMES), "cards_placed": count, "credited": credited}
