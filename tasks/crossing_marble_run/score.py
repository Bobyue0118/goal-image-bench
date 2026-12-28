"""Score the load paths, the splice, and an unassisted run through the crossing."""

from collections import deque
from itertools import product

import numpy as np
from scipy.spatial.transform import Rotation

# Pairs of positions on the ball centreline in each section's own frame, millimetres.
RUN = {
    "launch_lane": ((-46, 0, 78), (50, 0, 63)),
    "bridge": ((-40, 0, 49), (45, 0, 37)),
    "high": ((-38, -10, 121), (38, -10, 109)),
    "low": ((-38, -10, 94), (38, -10, 82)),
    "return_lane": ((-58, 0, 60), (53, 0, 42)),
    "catcher": ((-29, 0, 35), (36, 0, 26)),
}
TRESTLES = ("west", "east")
# Spans of the timber, sampled at ends and corners of the relevant bearing faces.
EXTENTS = {
    "launch_lane": (84, 28, 80),
    "bridge": (72, 28, 47),
    "high": (81, 28, 110),
    "low": (81, 28, 90),
    "return_lane": (95, 28, 42),
    "catcher": (59, 28, 34),
    "west": (24, 28, 98),
    "east": (24, 28, 98),
}


def world(pose, local):
    return Rotation.from_quat(pose[3:]).apply(local) + np.asarray(pose[:3]) * 1000


def touches(frame):
    result = {}
    for c in frame["contacts"]:
        if c["normal_N"] > 0.005:
            a, b = c["bodies"]
            result.setdefault(a, set()).add(b)
            result.setdefault(b, set()).add(a)
    return result


def robot(others):
    return any(k.startswith(("left_yam", "right_yam")) for k in others)


def score(record, goals):
    goal = goals["catch"]
    gates = [(name, p) for name, points in RUN.items() for p in world(goal[name], points)]
    tail = deque(maxlen=16)
    current = best = 0
    for f in record:
        contact = touches(f)
        tail.append((f["poses"], contact))
        ball = contact.get("marble", set())
        if "world" in ball or robot(ball) or any(robot(contact.get(k, ())) for k in ball):
            current = 0
        elif current < len(gates):
            lane, p = gates[current]
            if lane in ball and np.linalg.norm(1000 * np.asarray(f["poses"]["marble"][:3]) - p) < 27:
                current += 1
                best = max(best, current)

    def supported(name, *supports):
        cs = [c.get(name, set()) for _, c in tail]
        return (
            len(cs) == 16 and not any(map(robot, cs)) and all(sum(k in v for v in cs) >= 13 for k in supports)
        )

    def seat(name, target, *supports):
        if not supported(name, *supports):
            return 0.0
        x, y, z = EXTENTS[target]
        marks = np.array(list(product((-x, x), (-y, y), (0, z))))
        actual = np.array([world(row[name], marks) for row, _ in tail])
        if np.linalg.norm(actual - actual[-1], axis=-1).max() > 1.5:
            return 0.0
        choices = [marks]
        if target in TRESTLES:
            choices.append(marks * (-1, -1, 1))
        err = min(np.linalg.norm(actual - world(goal[target], m), axis=-1).max() for m in choices)
        return float(np.clip((18 - err) / 13, 0, 1))

    def splice(row):
        # The full-width nose must project >=6 mm into the socket, between both lips.
        nose = world(row["launch_lane"], list(product((96,), (-26, 26), (8, 18))))
        receiver = row["bridge"]
        x, y, z = Rotation.from_quat(receiver[3:]).inv().apply(nose - 1000 * np.asarray(receiver[:3])).T
        return x.max() <= -52.5 and x.min() >= -66 and z.min() > 4.5 and z.max() < 21.5 and abs(y.mean()) <= 4

    def keyed(trestle, deck, centre):
        # The top of the rib must enter the 24 mm wide, 8 mm deep groove.
        tip = list(product((-8, 8), (-22, 22), (105,)))
        fit = 1.0
        for row, _ in tail:
            p = row[deck]
            top = world(row[trestle], tip) - 1000 * np.asarray(p[:3])
            x, y, z = Rotation.from_quat(p[3:]).inv().apply(top).T
            clearance = min(12 - abs(x - centre).max(), 8 - z.max())
            # The groove is open at both ends. Allow partial overlap there.
            overlap = 1 - max(0, abs(y).max() - 28) / 44
            fit = min(fit, overlap, (z.min() - 0.5) / 6, 1 + clearance / 0.5)
        return max(0.0, fit)

    def frame_points(left, right):
        west = seat(left, "west", "world")
        east = seat(right, "east", "world")
        launch = min(west, seat("launch_lane", "launch_lane", "world", left))
        bridge = min(east, seat("bridge", "bridge", "world", right))
        if launch:
            launch = min(launch, keyed(left, "launch_lane", -38))
        if bridge:
            bridge = min(bridge, keyed(right, "bridge", 46))
        joined = min(launch, bridge) if all(splice(row) for row, _ in tail) else 0.0
        return dict(trestles=4 * (west + east), launch=8 * launch, bridge=8 * bridge, tenon=8 * joined)

    marks = max((frame_points(*TRESTLES), frame_points(*reversed(TRESTLES))), key=lambda d: sum(d.values()))
    for name, weight in [("return_lane", 11), ("low", 8), ("high", 8), ("catcher", 6)]:
        marks[name] = weight * seat(name, name, "world")
    marks["roll"] = 5 * (best // 2)
    ball_xyz = np.array([p["marble"][:3] for p, _ in tail]) * 1000
    caught = (
        current == len(gates)
        and supported("marble", "catcher")
        and np.linalg.norm(ball_xyz - ball_xyz[-1], axis=1).max() < 2
        and np.linalg.norm(ball_xyz - 1000 * np.asarray(goal["marble"][:3]), axis=1).max() < 7
    )
    marks["finish"] = 5 if caught else 0
    return dict(progress=float(sum(marks.values()) / 100), points=marks, sections=best // 2)
