"""Check the released assembly, downhill connections and the ball in its starting pocket."""

from collections import deque
from itertools import product

import numpy as np
from scipy.spatial.transform import Rotation

# Running surfaces in each part's frame, in millimetres. Evaluate the
# downhill path from the lip of the starter pocket, after the ball is nudged.
ANGLE = np.deg2rad((180 + 53.13010235415598) / 2 - 2.8)
ARC = np.linspace(-ANGLE / 2, ANGLE / 2, 17)


def bend(start, end):
    return np.c_[75 * np.sin(ARC), 75 * (np.cos(ARC) - 1), np.linspace(start, end, len(ARC))]


RUN = {
    "launch_lane": [(-26, 0, 56.4), (80, 0, 39)],
    "bridge": [(-72, 0, 36), (-53, 0, 33), (74, 0, 14)],
    "high": bend(42, 17),
    "low": bend(43, 20),
    "return_lane": [(-95, 0, 47), (101, 0, 16)],
    "catcher": [(-61, 0, 21.6), (54, 0, 5)],
}
TRESTLES = ("west", "east")
BENDS = ("high", "low")
# Spans of the timber, sampled at ends and corners of the relevant bearing faces.
EXTENTS = {
    "launch_lane": (84, 28, 80),
    "bridge": (72, 28, 47),
    "high": (81, 28, 43),
    "low": (81, 28, 52),
    "high_step": (33, 24.5, 67),
    "low_step": (33, 24.5, 38),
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


def fade(distance, full, zero):
    return float(np.clip((zero - distance) / (zero - full), 0, 1))


def joint(a, b):
    """Measure the two channel ends about their common tangent."""
    before, after = a[-1, :2] - a[-2, :2], b[1, :2] - b[0, :2]
    tangent = before / np.linalg.norm(before) + after / np.linalg.norm(after)
    if np.linalg.norm(tangent) < 1:
        return 0.0
    tangent /= np.linalg.norm(tangent)
    gap = b[0] - a[-1]
    lateral = abs(gap[:2] @ [-tangent[1], tangent[0]])
    # A 36 mm marble on a 44 mm bed has 4 mm clearance on each side.
    return min(fade(np.linalg.norm(gap), 12, 36), fade(lateral, 4, 8), fade(gap[2], 1, 4))


def clearance(placed, goal):
    # Check the ball envelope under the fixed 68 x 78 mm portal. Its frame
    # shares the target return's axes. The opening is centred 53 mm along it.
    x = np.linspace(0, 101, 102)
    z = 47 - (x + 95) * 31 / 196 + 18 * np.sqrt(1 + 0.135**2 + (31 / 196) ** 2)
    path = world(placed, np.c_[x, np.zeros_like(x), z])
    frame = Rotation.from_quat(goal[3:]).inv()
    u, v, h = frame.apply(path - np.asarray(goal[:3]) * 1000).T
    span = abs(u - 53) <= 24 + 18
    if not span.any():
        return 0.0
    margin = min(34 - abs(v[span]).max(), h[span].min(), 78 - h[span].max()) - 18
    return float(np.clip(margin / 4, 0, 1))


def score(record, goals):
    goal = goals["ready"]
    # The only history used is the final half-second of release and stability.
    frames = deque(record, maxlen=16)
    tail = [(f["poses"], touches(f)) for f in frames]

    def supported(name, *supports):
        cs = [c.get(name, set()) for _, c in tail]
        if len(cs) < 16 or any(map(robot, cs)):
            return False
        if name == "marble":
            return all(not (v - set(supports)) for v in cs) and sum(bool(v) for v in cs) >= 13
        # A side touch higher on a piece is not support at its base.
        for support in supports:
            bearing = 0
            for f, contacts in zip(frames, cs):
                if support in contacts and any(
                    c["normal_N"] > 0.005
                    and set(c["bodies"]) == {name, support}
                    and abs(c["xyz"][2] - f["poses"][name][2]) < 0.0015
                    for c in f["contacts"]
                ):
                    bearing += 1
            if bearing < 13:
                return False
        return True

    def seat(name, target, *supports):
        if not supported(name, *supports):
            return 0.0
        x, y, z = EXTENTS[target]
        marks = np.array(list(product((-x, x), (-y, y), (0, z))))
        actual = np.array([world(row[name], marks) for row, _ in tail])
        if np.linalg.norm(actual - actual[-1], axis=-1).max() > 1.5:
            return 0.0
        choices = [marks]
        if target in TRESTLES or target.endswith("_step"):
            choices.append(marks * (-1, -1, 1))
        err = min(np.linalg.norm(actual - world(goal[target], m), axis=-1).max() for m in choices)
        return fade(err, 5, 18)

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
    marks["return_lane"] = 11 * seat("return_lane", "return_lane", "world")
    parts = list(RUN)
    for i, target in enumerate(BENDS):
        step = target + "_step"
        support = seat(step, step, "world")
        curve, parts[i + 2] = max((seat(name, target, step), name) for name in BENDS)
        marks[target] = 8 * min(support, curve)
    marks["catcher"] = 6 * seat("catcher", "catcher", "world")

    # Each connection depends only on its own neighbours and their supports.
    posed = tail[-1][0]
    paths = [world(posed[k], RUN[k]) for k in parts]
    weights = [
        marks[k] / n
        for k, n in zip(("launch", "bridge", "high", "low", "return_lane", "catcher"), (8, 8, 8, 8, 11, 6))
    ]
    for i, path in enumerate(paths):
        if np.any(np.diff(path[:, 2]) >= 0):
            weights[i] = 0.0
    for i, name in enumerate(("splice", "entry", "turn", "exit", "outlet")):
        fit = min(weights[i], weights[i + 1])
        if i == 0:
            fit = min(fit, marks["tenon"] / 8)
        marks[name] = 5 * min(fit, joint(paths[i], paths[i + 1])) if fit else 0.0
    passage = clearance(posed["return_lane"], goal["return_lane"]) if weights[4] else 0.0
    marks["crossing"] = 5 * min(weights[4], marks["tenon"] / 8, passage)

    marks["marble"] = 0.0
    if supported("marble", "launch_lane") and marks["launch"]:
        centres = np.array([row["marble"][:3] for row, _ in tail]) * 1000
        rest = [world(row["launch_lane"], [-46, 0, 71.26]) for row, _ in tail]
        err = np.linalg.norm(centres - rest, axis=1).max()
        if np.linalg.norm(centres - centres[-1], axis=1).max() < 2:
            marks["marble"] = 5 * min(marks["launch"] / 8, fade(err, 5, 20))
    return dict(progress=float(sum(marks.values()) / 100), points=marks)
