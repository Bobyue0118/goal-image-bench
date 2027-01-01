"""Score one spray-ball impact on the specified moving target."""

from math import atan2, dist, pi, remainder

import numpy as np
from layout import GOAL_TIME, ROTATION_PERIOD, TARGET_CENTRES, TARGET_NAME, target_pose
from scipy.spatial.transform import Rotation

HOLD_S = 0.25
TIMING_FULL_MS = 10.0
TIMING_ZERO_MS = 120.0
PHASE_FULL_MS = 10.0
PHASE_ZERO_MS = 100.0
CENTRE_FULL_MM = 8.0
CENTRE_ZERO_MM = 30.0


def phase_error_ms(pose, target, period_ms):
    relative = Rotation.from_quat(target[3:]).inv() * Rotation.from_quat(pose[3:])
    x, y, z, w = relative.as_quat()
    if dist(pose[:3], target[:3]) > 0.0005 or x * x + y * y > 0.0001:
        return None
    return remainder(-atan2(z, w) * period_ms / pi, period_ms)


def _contact_bodies(contact):
    return set(contact["bodies"])


def score(record, goals):
    del goals
    pressed = False
    held = False
    impact = None
    centre_error = None
    impact_target = None
    for frame in record:
        for contact in frame["contacts"]:
            if contact["normal_N"] <= 0:
                continue
            bodies = _contact_bodies(contact)
            if "button" in bodies and any(name.startswith("panda_") for name in bodies):
                pressed = True
                if frame["seconds"] >= record.last["seconds"] - HOLD_S:
                    held = True
            if "projectile" in bodies and any(name.startswith("target_") for name in bodies):
                target = next(name.removeprefix("target_") for name in bodies if name.startswith("target_"))
                if impact is None:
                    impact = frame
                    impact_target = target
                    xyz = np.asarray(contact["xyz"], float) * 1000
                    goal = TARGET_CENTRES.get(target)
                    centre_error = (
                        float(np.linalg.norm(xyz[[0, 2]] - goal[[0, 2]])) if goal is not None else None
                    )
    if not pressed or held or impact is None or impact_target != TARGET_NAME or centre_error is None:
        return dict(
            progress=0.0,
            hit=False,
            button_pressed=pressed,
            released=not held,
            impact_error_ms=None if impact is None else round((impact["seconds"] - GOAL_TIME) * 1000, 3),
            phase_error_ms=None,
            centre_error_mm=centre_error,
        )

    impact_error = (impact["seconds"] - GOAL_TIME) * 1000
    phase_error = phase_error_ms(
        impact["poses"]["target_" + TARGET_NAME], target_pose(TARGET_NAME, GOAL_TIME), ROTATION_PERIOD * 1000
    )
    if phase_error is None:
        return dict(
            progress=0.0,
            hit=False,
            button_pressed=True,
            released=True,
            impact_error_ms=impact_error,
            phase_error_ms=None,
            centre_error_mm=centre_error,
        )
    timing_credit = (
        1.0
        if abs(impact_error) <= TIMING_FULL_MS
        else max(0.0, (TIMING_ZERO_MS - abs(impact_error)) / (TIMING_ZERO_MS - TIMING_FULL_MS))
    )
    phase_credit = (
        1.0
        if abs(phase_error) <= PHASE_FULL_MS
        else max(0.0, (PHASE_ZERO_MS - abs(phase_error)) / (PHASE_ZERO_MS - PHASE_FULL_MS))
    )
    centre_credit = (
        1.0
        if centre_error <= CENTRE_FULL_MM
        else max(0.0, (CENTRE_ZERO_MM - centre_error) / (CENTRE_ZERO_MM - CENTRE_FULL_MM))
    )
    progress = float(min(timing_credit, phase_credit) * centre_credit)
    return dict(
        progress=progress,
        hit=progress > 0,
        button_pressed=True,
        released=True,
        impact_error_ms=round(impact_error, 3),
        phase_error_ms=round(phase_error, 3),
        centre_error_mm=round(centre_error, 3),
    )
