"""Inspect the joints, colour sequence, captive balls and supported journals."""

import numpy as np
from scipy.spatial.transform import Rotation

DISCS = ("disc_left", "disc_right")
BALLS = ("marble1", "marble2")
RODS = tuple(f"rod{i}" for i in range(12))
ANGLES = np.deg2rad(15 + 30 * np.arange(12))
BORES = 65 * np.column_stack((np.cos(ANGLES), np.sin(ANGLES)))


def pose(row):
    return np.array(row[:3]) * 1000, Rotation.from_quat(row[3:]).as_matrix()


def socket(center, axis):
    # Disc coordinates in mm. Local +Z points outwards through the journal.
    end = 1 if axis[2] > 0 else -1
    direction = axis * end
    if direction[2] < np.cos(np.deg2rad(7)):
        return None
    tip = center + direction * 77
    depth = tip[2] + 12.5
    if not 13 <= depth <= 18:
        return None
    mouth = tip - direction * depth / direction[2]
    error = np.linalg.norm(BORES - tip[:2], axis=1)
    hole = int(error.argmin())
    if error[hole] <= 2 and np.linalg.norm(BORES[hole] - mouth[:2]) <= 2:
        return hole, end


def in_fork(base, axis, goal, contacts):
    target, basis = pose(goal)
    delta = basis.T @ (base - target)
    if np.linalg.norm(delta[:2]) > 3.5 or abs(delta[2]) > 6 or axis @ basis[:, 2] < np.cos(np.deg2rad(4)):
        return False
    # The two forks bear the journals 30.5 mm outboard of the discs.
    seat = target + 30.5 * basis[:, 2] - [0, 0, 12]
    return any(np.all(np.abs(point - seat) <= [16, 14, 5]) for point in contacts)


def inspect(frame, goals):
    held = set()
    supports = {key: [] for key in DISCS}
    for contact in frame["contacts"]:
        if contact["normal_N"] <= 0.005:
            continue
        a, b = contact["bodies"]
        if "_yam_" in a or "_yam_" in b:
            held.update((a, b))
        if "world" in (a, b):
            key = b if a == "world" else a
            if key in supports:
                supports[key].append(np.array(contact["xyz"]) * 1000)

    joints, journals = set(), set()
    inside = set(BALLS) - held
    parts = {k: pose(row) for k, row in frame["poses"].items()}
    for disc in DISCS:
        if disc in held:
            inside.clear()
            continue
        base, axes = parts[disc]
        for side in DISCS:
            if in_fork(base, axes[:, 2], goals[side], supports[disc]):
                journals.add((disc, side))

        slots = {}
        for i, name in enumerate(RODS):
            if name in held:
                continue
            origin, rot = parts[name]
            result = socket(axes.T @ (origin - base), axes.T @ rot[:, 2])
            if result is not None:
                hole, end = result
                slots[hole] = None if hole in slots else (disc, hole, i, end)
        joints.update(j for j in slots.values() if j is not None)

        for ball in BALLS:
            position = axes.T @ (parts[ball][0] - base)
            if position[2] > -39.5 or np.linalg.norm(position[:2]) > 52:
                inside.discard(ball)
    return joints, journals, inside


def score(record, goals):
    end = record.last["seconds"]
    joints, journals, inside = set(), set(), set()
    if end >= 0.4:
        samples = [inspect(f, goals["rattle"]) for f in record if f["seconds"] >= end - 0.4]
        joints, journals, inside = (set.intersection(*group) for group in zip(*samples, strict=True))

    # A bridge uses opposite rod ends. Reversing the roller or turning it
    # around its axle preserves the pictured cycle of colours.
    right = {(i, sign) for d, _, i, sign in joints if d == DISCS[1]}
    paired = {h: i for d, h, i, sign in joints if d == DISCS[0] and (i, -sign) in right}
    colours = max(
        sum((offset + order * i) % 12 == h for h, i in paired.items())
        for order in (-1, 1)
        for offset in range(12)
    )
    # A single missing bar leaves a 54 mm gap. Two adjacent missing bars
    # leave enough room for a 59.2 mm ball to escape.
    if any(h not in paired and (h + 1) % 12 not in paired for h in range(12)):
        inside.clear()
    points = len(joints) + colours + 2 * len(inside) + 4 * len(journals)
    return {
        "progress": points / 48,
        "seated": {key: [RODS[i] for d, _, i, _ in sorted(joints) if d == key] for key in DISCS},
        "paired": len(paired),
        "colours": colours,
        "captured": sorted(inside),
        "mounted": sorted(side for _, side in journals),
    }
