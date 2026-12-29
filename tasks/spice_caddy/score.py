"""Inspect the actual joints and the arrangement of the jars after release."""

import numpy as np
from scipy.spatial.transform import Rotation

SIDES = ("left", "right")
JARS = ("pepper", "salt", "paprika")
POINTS = {name: 10 for name in JARS}
POINTS.update(left_end=15, right_end=15, left_key=10, right_key=10, handle=20)
DIVIDERS = ("left_divider", "right_divider")
POINTS.update(dict.fromkeys(DIVIDERS, 10))
HOLD = 0.5


def pose(row):
    return 1000 * np.array(row[:3]), Rotation.from_quat(row[3:]).as_matrix()


def aligned(cosine, degrees):
    return cosine >= np.cos(np.radians(degrees))


def journal_fits(end, shaft):
    # Local -X is the inside face of either end. The socket extends from
    # x = -8.5 to +3.5 mm. Test both the mouth and the end of the journal.
    base, axes = end
    centre, rod = shaft
    axis = axes.T @ rod[:, 0]
    if not aligned(abs(axis[0]), 3):
        return False
    if axis[0] < 0:
        axis = -axis
    tip = axes.T @ (centre - base) + 108.6 * axis - [0, 0, 128]
    depth = tip[0] + 8.5
    mouth = tip - axis * depth / axis[0]
    return 7.5 <= depth <= 12.6 and np.linalg.norm(tip[1:]) <= 1.4 and np.linalg.norm(mouth[1:]) <= 1.4


def divider_fits(blade, slot_x):
    # The straight portion of each 6.24 mm groove runs from the floor to z=28.
    # Test the 5 mm blade at both ends, below the flared entrances. Both faces
    # are interchangeable, so a half turn about any local axis is immaterial.
    center, axes = blade
    if not aligned(abs(axes[2, 2]), 4) or not aligned(abs(axes[1, 1]), 3):
        return False
    up = axes[:, 2] if axes[2, 2] > 0 else -axes[:, 2]
    for sign in (-1, 1):
        end = center + sign * 31 * axes[:, 1]
        foot = end - 9.5 * up
        if abs(foot[2] - 12) > 1.0:
            return False
        for point in (foot, end + 6 * up):
            if abs(point[0] - slot_x) > 0.95 or not 29.85 <= abs(point[1]) <= 32.1:
                return False
    return True


def settled(frame, last):
    held = set()
    for contact in frame["contacts"]:
        names = contact["bodies"]
        if contact["normal_N"] > 0.02 and any("_yam_" in b for b in names):
            held.update(names)
    available = set()
    for name, row in frame["poses"].items():
        reference = last["poses"][name]
        if (
            name not in held
            and np.linalg.norm(np.subtract(row[:3], reference[:3])) <= 0.001
            and aligned(abs(np.dot(row[3:], reference[3:])), 1)
        ):
            available.add(name.removeprefix("caddy_"))
    return available


def joints(frame, goals, available):
    parts = {k.removeprefix("caddy_"): pose(v) for k, v in frame["poses"].items()}
    base, axes = parts["tray"]
    if "tray" not in available or abs(base[2]) > 1.5 or not aligned(axes[2, 2], 3):
        return set()
    # The carrier is symmetric. Index the wells from image left to right.
    if axes[0, 0] < 0:
        axes = axes @ np.diag([-1, -1, 1])
    rel = {k: (axes.T @ (p - base), axes.T @ r) for k, (p, r) in parts.items()}
    earned = set()
    for name in JARS:
        pos, orient = rel[name]
        offset = pos - goals[name][0]
        if name in available and aligned(orient[2, 2], 5) and np.all(abs(offset) <= [7.6, 7.1, 1.3]):
            earned.add(name)
    for slot in DIVIDERS:
        if any(name in available and divider_fits(rel[name], goals[slot][0][0]) for name in DIVIDERS):
            earned.add(slot)
    fitted = []
    for side in SIDES:
        end = side + "_end"
        key = side + "_key"
        for source in SIDES:
            name = source + "_end"
            pos, orient = rel[name]
            goal, target = goals[end]
            if (
                name in available
                and np.all(abs(pos - goal) <= [2.0, 1.4, 1.2])
                and aligned((np.trace(target.T @ orient) - 1) / 2, 2.5)
            ):
                earned.add(end)
                fitted.append(parts[name])
                break
        if end not in earned:
            continue
        for source in SIDES:
            name = source + "_key"
            pos, orient = rel[name]
            if (
                name in available
                and np.all(abs(pos - goals[key][0]) <= [1.2, 1.1, 1.6])
                and aligned(orient[2, 2], 4)
                and aligned(abs(orient[0, 0]), 6)
            ):
                earned.add(key)
    if (
        "handle" in available
        and len(fitted) == 2
        and all(journal_fits(end, parts["handle"]) for end in fitted)
    ):
        earned.add("handle")
    return earned


def score(record, goals):
    target = {k.removeprefix("caddy_"): pose(v) for k, v in goals["assembled"].items()}
    last = record.last
    earned = set(POINTS)
    if last["seconds"] - record.first["seconds"] < HOLD:
        earned.clear()
    for frame in record:
        if frame["seconds"] < last["seconds"] - HOLD:
            continue
        earned.intersection_update(joints(frame, target, settled(frame, last)))
    breakdown = {k: v if k in earned else 0 for k, v in POINTS.items()}
    return {"progress": sum(breakdown.values()) / sum(POINTS.values()), "points": breakdown}
