"""Score each stable, released section of the pictured building."""

import numpy as np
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
    """Check a 12 mm span across the tenon in the receiving gate's frame."""
    side = 1 if wing == "east" else -1
    end = 44 if gate == "river" else -44
    w, g = poses[wing], poses[gate]
    origin = 1000 * np.subtract(w[:3], g[:3])
    to_gate = Rotation.from_quat(g[3:]).inv()
    to_world = Rotation.from_quat(w[3:])
    for y in (end - 6, end + 6):
        # Tongue centreline and shoulder at the inside of the raised post.
        tip, shoulder = to_gate.apply(
            origin + to_world.apply([[-11.5 * side, y, 17], [1.5 * side, y, 27]])
        )
        # At least 5 mm under the cheek, with the post outside its edge.
        if not (
            43.5 <= side * tip[0] <= 51
            and 14 <= tip[2] <= 22
            and 55.5 <= side * shoulder[0] <= 64
            and max(abs(tip[1]), abs(shoulder[1])) <= 12
        ):
            return False
    return True


def score(record, goals):
    final = record.last
    frames = [f for f in record if f["seconds"] >= final["seconds"] - 0.4]
    target = goals["pavilion"]
    settled = {name: final["seconds"] >= 0.4 for name in POINTS}
    aligned = {name: True for name in POINTS}
    bearings = set(TIES)
    for f in frames:
        touching = {n: set() for n in POINTS}
        for c in f["contacts"]:
            if c["normal_N"] > 0.005:
                a, b = c["bodies"]
                if a in touching:
                    touching[a].add(b)
                if b in touching:
                    touching[b].add(a)
        bearings.intersection_update(touching["gallery"])
        for lower, upper in zip(ROOFS, ROOFS[1:]):
            if lower not in touching[upper]:
                settled[upper] = False
        for name in POINTS:
            p = f["poses"][name]
            if not within(name, p, target[name]):
                aligned[name] = False
            end = final["poses"][name]
            if (
                np.linalg.norm(np.subtract(p[:3], end[:3])) > 0.0008
                or abs(np.dot(p[3:], end[3:])) < np.cos(np.deg2rad(0.5))
                or any(k.startswith(("left_", "right_")) for k in touching[name])
                or (name not in ROOFS and "world" not in touching[name])
            ):
                settled[name] = False
    earned = {gate: POINTS[gate] if settled[gate] and aligned[gate] else 0 for gate in GATES}
    # Each end locks independently. A misplaced inscription can lose its own
    # points without removing a physical load path through a seated joint.
    corners = 0
    for wing in TIES:
        ends = sum(
            1
            for gate in GATES
            if settled[wing] and settled[gate] and all(captured(f["poses"], wing, gate) for f in frames)
        )
        earned[wing] = POINTS[wing] * ends / 2 if aligned[wing] else 0
        if wing in bearings:
            corners += ends
    for roof in ROOFS:
        if not settled[roof]:
            corners = 0
        earned[roof] = POINTS[roof] * corners / 4 if aligned[roof] else 0
    return {"progress": sum(earned.values()) / 100, "points": earned}
