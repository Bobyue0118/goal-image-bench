"""Score each stable, released section of the pictured building."""

import numpy as np
from joinery import KEYS, SCALE
from scipy.spatial.transform import Rotation

POINTS = dict(river=8, portico=8, west=12, east=12, gallery=16, balcony=16, attic=14, crown=14)
GATES = ("river", "portico")
TIES = ("west", "east")
ROOFS = ("gallery", "balcony", "attic", "crown")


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


def captured(poses, wing, gate):
    """Return the physical tongue and slot engaged across a 15 mm span."""
    outward = 1 if wing == "east" else -1
    w, g = poses[wing], poses[gate]
    origin = (1000 / SCALE) * np.subtract(w[:3], g[:3])
    to_gate = Rotation.from_quat(g[3:]).inv()
    to_world = Rotation.from_quat(w[3:])
    # Both gates have two identical sockets. Locate the facing ends in each
    # part's own frame, even if a gate is reversed or the ties trade places.
    side = 1 if to_gate.apply(origin)[0] > 0 else -1
    end = 44 if to_world.inv().apply(origin)[1] < 0 else -44
    for y in (end - 6, end + 6):
        # Tongue centreline and shoulder at the inside of the raised post.
        tip, shoulder = to_gate.apply(
            origin + to_world.apply([[-11.5 * outward, y, 17], [1.5 * outward, y, 27]])
        )
        # At least 6.25 mm under the cheek, with the post outside its edge.
        if not (
            43.5 <= side * tip[0] <= 51
            and 14 <= tip[2] <= 22
            and 55.5 <= side * shoulder[0] <= 64
            and max(abs(tip[1]), abs(shoulder[1])) <= 12
        ):
            return None
    return end, side


def engaged(poses, lower, upper, seat):
    """Measure the T foot under both cheeks in the receiver's local frame."""
    side, length, width, gap = KEYS[upper]
    a, b = poses[lower], poses[upper]
    origin = (1000 / SCALE) * np.subtract(b[:3], a[:3])
    below = Rotation.from_quat(a[3:]).inv()
    above = Rotation.from_quat(b[3:])
    # The two flanges must each extend under the lip by at least 1.25 mm over
    # a 10 mm span. The foot is 5 mm thick and the pocket is 15 mm deep.
    for x in (-4, 4):
        ends = below.apply(origin + above.apply([[x, -width / 2, -6], [x, width / 2, -6]]))
        if min(ends[:, 1]) > -gap / 2 - 1 or max(ends[:, 1]) < gap / 2 + 1:
            return False
        for tx, _, tz in ends:
            if not (-length / 2 - 4 <= side * tx <= length / 2 - 2 and -8.5 <= tz - seat <= -3):
                return False
    return True


def bearing(poses, lower, upper, points, target):
    """Find a loaded contact on both mating planes, even on a tilted roof."""
    if not points:
        return False

    def height(name):
        pose = poses[name]
        up = Rotation.from_quat(pose[3:]).as_matrix()[:, 2]
        return np.subtract(points, pose[:3]) @ up

    seat = target[upper][2] - target[lower][2]
    return np.any((abs(height(lower) - seat) <= 0.001) & (abs(height(upper)) <= 0.001))


def score(record, goals):
    final = record.last
    frames = [f for f in record if f["seconds"] >= final["seconds"] - 0.4]
    target = goals["pavilion"]
    settled = {name: final["seconds"] >= 0.4 for name in POINTS}
    aligned = {name: True for name in POINTS}
    bearings = set(TIES)
    locked = set(KEYS)
    for f in frames:
        touching = {n: {} for n in POINTS}
        for c in f["contacts"]:
            if c["normal_N"] > 0.005:
                a, b = c["bodies"]
                if a in touching:
                    touching[a].setdefault(b, []).append(c["xyz"])
                if b in touching:
                    touching[b].setdefault(a, []).append(c["xyz"])
        for tie in tuple(bearings):
            if not bearing(f["poses"], tie, "gallery", touching["gallery"].get(tie), target):
                bearings.remove(tie)
        for lower, upper in zip(ROOFS, ROOFS[1:]):
            seat = (1000 / SCALE) * (target[upper][2] - target[lower][2])
            if not bearing(f["poses"], lower, upper, touching[upper].get(lower), target):
                settled[upper] = False
            if upper in KEYS and not engaged(f["poses"], lower, upper, seat):
                locked.discard(upper)
        for name in POINTS:
            p = f["poses"][name]
            if not within(name, p, target[name]):
                aligned[name] = False
            end = final["poses"][name]
            if (
                np.linalg.norm(np.subtract(p[:3], end[:3])) > 0.0008
                or abs(np.dot(p[3:], end[3:])) < np.cos(np.deg2rad(0.5))
                or any(k.startswith(("left_", "right_")) for k in touching[name])
                or (
                    name not in ROOFS
                    and not any(abs(q[2] - target[name][2]) <= 0.001 for q in touching[name].get("world", ()))
                )
            ):
                settled[name] = False
    earned = {gate: POINTS[gate] if settled[gate] and aligned[gate] else 0 for gate in GATES}
    # Each end locks independently. A misplaced inscription can lose its own
    # points without removing a physical load path through a seated joint.
    sockets = set()
    corners = 0
    for wing in TIES:
        ends = set()
        for gate in GATES:
            if not (settled[wing] and settled[gate]):
                continue
            joint = captured(final["poses"], wing, gate)
            if joint is None or any(captured(f["poses"], wing, gate) != joint for f in frames):
                continue
            end, side = joint
            if end not in ends and (gate, side) not in sockets:
                ends.add(end)
                sockets.add((gate, side))
        # Half the points on each end are for the joint itself.
        earned[wing] = POINTS[wing] * len(ends) / (2 if aligned[wing] else 4)
        if wing in bearings:
            corners += len(ends)
    # A roof can rest on its receiver without locking. Follow the actual
    # load path separately so the next key can still earn its own credit.
    supported = any(settled[tie] for tie in bearings)
    for roof in ROOFS:
        supported = supported and settled[roof]
        if not supported or (roof in KEYS and roof not in locked):
            corners = 0
        joint = POINTS[roof] / 2 if roof in KEYS else 0
        earned[roof] = joint if supported and roof in locked else 0
        if aligned[roof]:
            earned[roof] += (POINTS[roof] - joint) * corners / 4
    return {"progress": sum(earned.values()) / 100, "points": earned}
