"""Read the settled chronograph. The 30 Hz exposure time is not a stopwatch."""

from math import atan2, dist, pi, remainder

from layout import LANES
from scipy.spatial.transform import Rotation

HOLD_S = 0.25
LIMIT_MS = 10


def phase_ms(pose, target, period_ms):
    """Clockwise twist relative to a target on the same inclined axle."""
    relative = Rotation.from_quat(target[3:]).inv() * Rotation.from_quat(pose[3:])
    x, y, z, w = relative.as_quat()
    if dist(pose[:3], target[:3]) > 0.0005 or x * x + y * y > 0.0001:
        return None
    return remainder(-atan2(z, w) * period_ms / pi, period_ms)


def error_ms(poses, target, lane):
    sweep, register = "sweep_" + lane, "seconds_" + lane
    fine = phase_ms(poses[sweep], target[sweep], 1000)
    coarse = phase_ms(poses[register], target[register], 30000)
    if fine is None or coarse is None:
        return None
    # Resolve the integer second with the register, including across zero.
    elapsed = fine + 1000 * round((coarse - fine) / 1000)
    if abs(coarse - elapsed) > 3:
        return None
    return round(remainder(elapsed, 30000), 3) + 0.0


def credit(ms):
    """10% for stopping, up to 60% more for proximity, 30% for the precision window."""
    if ms is None:
        return 0.0
    if abs(ms) <= LIMIT_MS:
        return 1.0
    whole = max(0, min(1, (1000 - abs(ms)) / 900))
    fine = max(0, (100 - abs(ms)) / 90)
    return 0.10 + 0.25 * whole + 0.35 * fine


def score(record, goals):
    target = goals["finish"]
    pressed = set()
    held = set()
    recent = []
    start = record.last["seconds"] - HOLD_S
    for frame in record:
        for contact in frame["contacts"]:
            if contact["normal_N"] <= 0:
                continue
            a, b = contact["bodies"]
            if a.startswith("panda_"):
                a, b = b, a
            if a.startswith("key_") and b.startswith("panda_"):
                pressed.add(a)
                if frame["seconds"] >= start:
                    held.add(a)
        if frame["seconds"] >= start:
            recent.append(frame["poses"])

    channels = {}
    for lane in LANES:
        key = "key_" + lane
        latched = start >= 0 and all(dist(p[key][:3], target[key][:3]) <= 0.0004 for p in recent)
        stopped = False
        error = None
        if key in pressed and key not in held and latched:
            errors = [error_ms(p, target, lane) for p in recent]
            if None not in errors and all(abs(remainder(e - errors[-1], 30000)) <= 0.2 for e in errors):
                stopped = True
                error = errors[-1]
        channels[lane] = dict(
            pressed=key in pressed,
            released=key not in held,
            stopped=stopped,
            error_ms=error,
            credit=credit(error),
        )
    return dict(progress=sum(row["credit"] for row in channels.values()) / len(LANES), channels=channels)
