"""Measure the bearing fits and tooth engagement in the settled assembly."""

from math import atan2, cos, pi, radians, remainder

import numpy as np
from layout import FEET, LEVELS, PIVOTS, TEETH, WHEELS
from numpy.linalg import norm
from scipy.spatial.transform import Rotation


def released(record):
    """Exclude only parts still moving or directly supported by the arm."""
    last = record.last
    free = set(last["poses"]) if last["seconds"] >= 0.5 else set()
    for frame in record:
        if frame["seconds"] < last["seconds"] - 0.5:
            continue
        for contact in frame["contacts"]:
            if any(name.startswith("panda_") for name in contact["bodies"]):
                free.difference_update(contact["bodies"])
        for name in list(free):
            p, q = np.array(frame["poses"][name]), np.array(last["poses"][name])
            if norm(p[:3] - q[:3]) > 0.0008 or abs(p[3:] @ q[3:]) < cos(radians(0.35)):
                free.remove(name)
    return free


def square_fit(position, axes, planes, half_width):
    """Pass the full 9 mm stem cross section through a set of transverse planes."""
    if abs(axes[0, 0]) < 0.99:
        return False
    slope = axes[1:, 0] / axes[0, 0]
    cross = axes[1:, 1:] - np.outer(slope, axes[0, 1:])
    extent = 4.5 * abs(cross).sum(axis=1)
    for x in planes:
        centre = position[1:] + slope * (x - position[0])
        if abs(centre).max() > half_width or (abs(centre) + extent).max() > half_width + 0.50:
            return False
        if not -67 <= (x - position[0]) / axes[0, 0] <= -15:
            return False
    return True


def score(record, goals):
    goal = goals["bridge_and_crown"]
    last = record.last["poses"]
    # Bearing depths, alignment and tooth phase are measured in the case frame.
    local = Rotation.from_quat(goal["bridge"][3:]).inv()
    pos = {k: local.apply(v[:3]) * 1000 for k, v in last.items()}
    rot = {k: (local * Rotation.from_quat(v[3:])).as_matrix() for k, v in last.items()}
    target = {k: local.apply(v[:3]) * 1000 for k, v in goal.items()}
    free = released(record)

    def at(name, offset):
        return pos[name] + rot[name] @ offset

    # Each arbor enters a stepped 14 mm deep jewel bore and rests on an endstone.
    bearings = {}
    for name in WHEELS:
        low = at(name, [0, 0, 10]) - target[name]
        high = at(name, [0, 0, 22]) - target[name]
        error = max(norm(low[:2]), norm(high[:2]))
        inserted = name in free and rot[name][2, 2] > 0.99 and error <= 1.7 and 9.2 <= low[2] <= 19
        seated = inserted and low[2] <= 10.65 and rot[name][2, 2] >= cos(radians(2))
        bearings[name] = 7 if seated else 2 if inserted else 0

    # Gear phase is periodic. Measure backlash in mm along the pitch circle,
    # correcting for a rotated line of centres and allowing renewed indexing.
    train = {}
    for a, b, z, (n, m) in zip(WHEELS, WHEELS[1:], LEVELS, TEETH):
        delta = at(b, [0, 0, z]) - at(a, [0, 0, z])
        ideal = target[b] - target[a]
        span = norm(ideal[:2])
        clearance = norm(delta[:2]) - span
        line = atan2(delta[1], delta[0]) - atan2(ideal[1], ideal[0])
        ya, yb = (atan2(rot[k][1, 0], rot[k][0, 0]) for k in (a, b))
        phase = remainder(n * ya + m * yb - (n + m) * line, 2 * pi)
        backlash = abs(phase) * span / (n + m)
        meshed = (
            bearings[a] == bearings[b] == 7
            and abs(delta[2]) <= 1.2
            and -1.1 <= clearance <= 1.5
            and backlash <= 1.10 + 0.37 * clearance
        )
        train[a + "_" + b] = 6 if meshed else 0

    # Independent checks for the feet on the plate and for four pivots in
    # their matching bridge bores, even when the top surface obscures them.
    bridge = "bridge"
    feet = 0
    caps = {}
    if bridge in free:
        for x, y in FEET:
            offset = at(bridge, [x, y, 24]) - target[bridge] - [x, y, 24]
            if norm(offset[:2]) <= 3.5 and abs(offset[2]) <= 0.8:
                feet += 2
        for k, (x, y) in zip(WHEELS[1:], PIVOTS[1:]):
            local = rot[bridge].T @ (at(k, [0, 0, 88]) - pos[bridge])
            aligned = norm(local[:2] - [x, y]) <= 2.55 and 86 <= local[2] <= 89.5
            caps[k] = 3 if bearings[k] == 7 and aligned else 0

    pin = "pinion"
    ends = [at(pin, [x, 0, 0]) - target[pin] for x in (-8.8, 8.8)]
    fitted = (
        pin in free
        and abs(rot[pin][0, 0]) >= 0.997
        and abs(pos[pin][0] - target[pin][0]) <= 1.55
        and all(abs(v[1]) <= 1.6 and abs(v[2]) <= 0.9 for v in ends)
    )

    # The outer port can accept the crown even with the winding pinion absent.
    crown = "crown"
    offset = pos[crown] - target[pin]
    entered = crown in free and rot[crown][0, 0] > 0 and square_fit(offset, rot[crown], (13, 30), 5.15)
    full = (
        entered
        and fitted
        and abs(pos[crown][0] - target[crown][0]) <= 2.5
        and square_fit(offset, rot[crown], (-15, -11), 5.15)
        and square_fit(rot[pin].T @ (pos[crown] - pos[pin]), rot[pin].T @ rot[crown], (-8, 8), 5.75)
    )
    winding = dict(pinion=8 if fitted else 0, stem=5 if entered else 0, coupled=8 if full else 0)
    points = sum(bearings.values()) + sum(train.values()) + feet + sum(caps.values()) + sum(winding.values())
    return dict(
        progress=points / 100, bearings=bearings, meshes=train, feet=feet, pivots=caps, winding=winding
    )
