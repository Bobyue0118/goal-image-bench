"""Measure the two jobs of the packet boat and the load path through a dry arch."""

from collections import deque
from math import acos, degrees, dist
from statistics import fmean

from scipy.spatial.transform import Rotation

SIDES = ("west", "east")
SEATS = tuple(f"{side}_springer" for side in SIDES)
HAUNCHES = tuple(f"{side}_haunch" for side in SIDES)
ARCH = (*SEATS, *HAUNCHES, "keystone")
TURN = Rotation.from_euler("z", 180, degrees=True)


def alignment(pose, goal, exchanged=False, can_reverse=False):
    # The matching opposite-side cuts have a half-turn between local frames.
    r = Rotation.from_quat(goal[3:]).inv() * Rotation.from_quat(pose[3:])
    angle = degrees((r * TURN if exchanged else r).magnitude())
    if can_reverse:
        angle = min(angle, degrees((r * TURN).magnitude()))
    delta = dist(pose[:3], goal[:3]) * 1000
    return max(0.0, min(1.0, (20 - delta) / 15, (25 - angle) / 20))


def loads(frame):
    pairs = set()
    held = set()
    for contact in frame["contacts"]:
        if contact["normal_N"] < 0.015:
            continue
        a, b = contact["bodies"]
        if a.startswith(("left_", "right_")):
            held.add(b)
        if b.startswith(("left_", "right_")):
            held.add(a)
        pairs.update([(a, b), (b, a)])
    return pairs, held


def assign(poses, goal):
    # A loose stone can cross the bridge without displacing its seated mate.
    def fit(slot, part):
        return alignment(poses[part], goal[slot], part != slot)

    slots = {k: k for k in poses}
    for a, b in (SEATS, HAUNCHES):
        if fit(a, b) + fit(b, a) > fit(a, a) + fit(b, b):
            slots[a], slots[b] = b, a
    return slots


def centering(frame, goal):
    poses = frame["poses"]
    pairs, held = loads(frame)
    if "packet" in held or ("packet", "world") not in pairs:
        return 0.0
    # A closed arch resting on the boat is no evidence of temporary centering.
    if all(("keystone", part) in pairs for part in HAUNCHES):
        return 0.0
    hull = alignment(poses["packet"], goal["packet"])
    if hull == 0:
        return 0.0
    slots = assign(poses, goal)
    points = hull
    for k in HAUNCHES:
        part = slots[k]
        if part not in held and ("packet", part) in pairs:
            points += min(hull, alignment(poses[part], goal[k], part != k))
    return points / 3


def final_state(frame, goal, stationary):
    poses = frame["poses"]
    pairs, held = loads(frame)
    slots = assign(poses, goal)

    def fit(k):
        part = slots[k]
        if part in held or part not in stationary:
            return 0.0
        return alignment(poses[part], goal[k], part != k, k in ("keystone", "coupe"))

    def bears(k, other):
        return (slots[k], slots.get(other, other)) in pairs

    seats = [fit(k) if bears(k, "world") else 0.0 for k in SEATS]
    haunches = [
        min(fit(k), seat) if bears(k, b) else 0.0 for k, b, seat in zip(HAUNCHES, SEATS, seats, strict=True)
    ]
    wedges = [
        min(fit("keystone"), v) if bears(k, "keystone") else 0.0
        for k, v in zip(HAUNCHES, haunches, strict=True)
    ]
    independent = not any(bears("packet", k) for k in ARCH)
    span = min(wedges) if independent else 0.0
    boat = fit("packet") if independent and bears("packet", "world") else 0.0
    deck = max([fit(k) for k in ARCH if bears("coupe", k)], default=0.0)
    car = min(fit("coupe"), deck)
    return dict(
        springers=fmean(seats),
        haunches=fmean(haunches),
        key=fmean(wedges),
        self_support=span,
        boat=boat,
        car=car,
    )


def settled(p, q):
    dot = abs(sum(x * y for x, y in zip(p[3:], q[3:], strict=True)))
    return dist(p[:3], q[:3]) <= 0.0015 and degrees(2 * acos(min(dot, 1.0))) <= 2.5


def score(record, goals):
    # Require sustained contact in the pictured temporary arrangement.
    peak = 0.0
    history = deque(maxlen=10)
    window = deque(maxlen=13)
    for frame in record:
        if peak < 1:
            history.append(centering(frame, goals["centering"]))
            if len(history) == history.maxlen:
                peak = max(peak, min(history))
        window.append(frame)
    end = record.last["poses"]
    stationary = {k for k in end if all(settled(row["poses"][k], end[k]) for row in window)}
    rows = [final_state(row, goals["crossing"], stationary) for row in window]
    marks = {k: min(r[k] for r in rows) for k in rows[0]}
    marks["centering"] = peak
    weights = dict(centering=15, springers=14, haunches=16, key=11, self_support=18, boat=13, car=13)
    return dict(progress=sum(weights[k] * v for k, v in marks.items()) / 100, components=marks)
