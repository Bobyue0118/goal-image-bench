"""Grade a loose dry arch and the boat that temporarily carries its haunches."""

from collections import deque
from math import acos, atan2, degrees, dist, pi
from statistics import fmean

import numpy as np
from scipy.spatial.transform import Rotation

PAIRS = tuple((f"west_{kind}", f"east_{kind}") for kind in ("pier", "seat", "ramp", "springer", "haunch"))
PIERS, SEATS, RAMPS, SPRINGERS, HAUNCHES = PAIRS
ARCH = (*SPRINGERS, *HAUNCHES, "keystone")
REVERSIBLE = (*PIERS, *SEATS, "trestle", "keystone", "coupe")
WEIGHTS = dict(
    canal=3,
    trestle=3,
    piers=6,
    seats=6,
    ramps=6,
    springers=8,
    haunches=8,
    key=8,
    self_support=15,
    boat=11,
    car=11,
    centering=15,
)


def loads(frame):
    contact = set()
    held = set()
    for c in frame["contacts"]:
        if c["normal_N"] < 0.015:
            continue
        a, b = c["bodies"]
        if a.startswith(("left_", "right_")):
            held.add(b)
        if b.startswith(("left_", "right_")):
            held.add(a)
        contact.update(((a, b), (b, a)))
    return contact, held


def horizontal(poses, goal, part):
    x, y, _ = Rotation.from_quat(poses[part][3:]).apply([1, 0, 0])
    return poses[part][:2], goal[part][:2], atan2(y, x)


def anchors(poses, goal):
    # Fit a horizontal rigid transform only. The water has a decorated front,
    # whereas the line joining the two identical piers is undirected.
    yield horizontal(poses, goal, "canal")
    a, b = np.array([poses[k][:2] for k in PIERS])
    u, v = np.array([goal[k][:2] for k in PIERS])
    dx, dy = b - a
    angle = atan2(dy, dx)
    for yaw in (angle, angle + pi):
        yield (a + b) / 2, (u + v) / 2, yaw


def match(poses, goal, anchor, names, pairs, assigned=None):
    here, there, yaw = anchor
    r = Rotation.from_euler("z", -yaw)
    xyz = r.apply(np.array([poses[k][:3] for k in names]) - [*here, 0]) + [*there, 0]
    rotations = r * Rotation.from_quat([poses[k][3:] for k in names])
    actual = dict(zip(names, zip(xyz, rotations, strict=True), strict=True))

    def fit(slot, piece):
        center, rotation = actual[piece]
        distance = dist(center, goal[slot][:3]) * 1000
        if distance >= 20:
            return 0.0
        delta = Rotation.from_quat(goal[slot][3:]).inv() * rotation
        # Quaternion scalar before and after a local half turn about z.
        _, _, z, w = abs(delta.as_quat())
        cosine = max(z, w) if slot in REVERSIBLE else (w if slot == piece else z)
        angle = degrees(2 * acos(min(1.0, cosine)))
        return max(0.0, min(1.0, (20 - distance) / 15, (25 - angle) / 20))

    slots = {k: k for k in names} if assigned is None else assigned
    quality = {k: fit(k, slots[k]) for k in names}
    for a, b in pairs:
        ab, ba = fit(a, b), fit(b, a)
        if ab + ba > quality[a] + quality[b]:
            slots[a], slots[b] = b, a
            quality[a], quality[b] = ab, ba
    return slots, quality


def closes_arch(poses, goal, contact):
    # Touching loose stones on the worktop cannot close the arch. Register on
    # the key in plan only, leaving all three heights relative to the table.
    if not all(("keystone", h) in contact for h in HAUNCHES):
        return False
    crown = ("keystone", *HAUNCHES)
    if any((k, "world") in contact for k in crown):
        return False
    anchor = horizontal(poses, goal, "keystone")
    _, fit = match(poses, goal, anchor, crown, (HAUNCHES,))
    return min(fit.values()) > 0


def centering(poses, goal, contact, held):
    if (
        {"packet", "canal", "trestle"} & held
        or ("canal", "world") not in contact
        or ("trestle", "canal") not in contact
        or ("packet", "trestle") not in contact
    ):
        return (0.0, 0.0, 0.0)
    names = ("canal", "trestle", "packet", *HAUNCHES)
    anchor = horizontal(poses, goal, "canal")
    slots, fit = match(poses, goal, anchor, names, (HAUNCHES,))
    hull = min(fit[k] for k in names[:3])
    return (
        hull,
        *(
            min(hull, fit[k]) if slots[k] not in held and (slots[k], "packet") in contact else 0.0
            for k in HAUNCHES
        ),
    )


def settled(p, q):
    dot = abs(sum(x * y for x, y in zip(p[3:], q[3:], strict=True)))
    return dist(p[:3], q[:3]) <= 0.0015 and degrees(2 * acos(min(1.0, dot))) <= 2.5


def placement(window, goal, anchor, contact, excluded):
    # Keep one assignment and one coordinate frame for the entire settling window.
    names = tuple(goal)
    slots, quality = match(window[-1]["poses"], goal, anchor, names, PAIRS)
    for k, piece in slots.items():
        if piece in excluded:
            quality[k] = 0.0
    for row in window:
        _, row_fit = match(row["poses"], goal, anchor, names, (), slots)
        for k in quality:
            quality[k] = min(quality[k], row_fit[k])

    def bearing(child, parent):
        if (slots[child], slots.get(parent, parent)) not in contact:
            return 0.0
        return min(quality[child], quality.get(parent, 1.0))

    def both(children, parents):
        return [bearing(c, p) for c, p in zip(children, parents, strict=True)]

    piers = both(PIERS, ("world", "world"))
    seats = both(SEATS, PIERS)
    ramps = both(RAMPS, PIERS)
    springers = both(SPRINGERS, SEATS)
    haunches = both(HAUNCHES, SPRINGERS)
    key = [bearing("keystone", h) for h in HAUNCHES]
    trestle = bearing("trestle", "canal")
    canal = min(bearing("canal", "world"), max(trestle, *piers))
    clear = not any(("packet", k) in row["loaded"] for row in window for k in ARCH)
    return dict(
        canal=canal,
        trestle=trestle,
        piers=fmean(piers),
        seats=fmean(seats),
        ramps=fmean(ramps),
        springers=fmean(springers),
        haunches=fmean(haunches),
        key=fmean(key),
        self_support=min(*piers, *seats, *springers, *haunches, *key) if clear else 0.0,
        boat=bearing("packet", "canal") if clear else 0.0,
        car=max(bearing("coupe", k) for k in ARCH),
    )


def total(marks):
    return sum(WEIGHTS[k] * value for k, value in marks.items())


def score(record, goals):
    history = deque(maxlen=10)
    window = deque(maxlen=13)
    peak = 0.0
    closed = False
    for frame in record:
        contact, held = loads(frame)
        closed = closed or closes_arch(frame["poses"], goals["crossing"], contact)
        if not closed and peak < 1:
            history.append(centering(frame["poses"], goals["centering"], contact, held))
            if len(history) == 10:
                peak = max(peak, fmean(min(col) for col in zip(*history, strict=True)))
        window.append(dict(poses=frame["poses"], loaded=contact, held=held))

    if len(window) < 13:
        marks = dict.fromkeys(WEIGHTS, 0.0)
        marks["centering"] = peak
        return dict(progress=total(marks) / 100, components=marks)
    end = window[-1]["poses"]
    goal = goals["crossing"]
    excluded = set.union(*(row["held"] for row in window))
    excluded.update(k for k in end if any(not settled(row["poses"][k], end[k]) for row in window))
    contacts = set.intersection(*(row["loaded"] for row in window))
    choices = (placement(window, goal, a, contacts, excluded) for a in anchors(end, goal))
    marks = max(choices, key=total)
    marks["centering"] = peak
    return dict(progress=total(marks) / 100, components=marks)
