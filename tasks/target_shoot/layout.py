"""Millimetre layout and the rolling-target timing model."""

from math import pi

import numpy as np
from scipy.spatial.transform import Rotation

TARGETS = ("red", "gold", "blue")
TARGET_NAME = "gold"
TARGET_CENTRES = {
    "red": np.array([92.0, 165.0, 145.0]),
    "gold": np.array([202.0, 165.0, 145.0]),
    "blue": np.array([312.0, 165.0, 145.0]),
}
BUTTON = np.array([100.0, 15.0, 65.0])
NOZZLE = np.array([202.0, 60.0, 150.0])
GOAL_TIME = 8.400
ROTATION_PERIOD = 6.400
INITIAL_PHASE = {"red": 0.35, "gold": 1.20, "blue": 2.35}
TARGET_RADIUS = 52.0
TARGET_THICKNESS = 14.0
BALL_RADIUS = 7.0


def target_phase(name, seconds):
    return INITIAL_PHASE[name] + 2 * pi * seconds / ROTATION_PERIOD


def target_rotation(name, seconds):
    # The wheel is a vertical XZ disc whose local +Z axle points down -Y.
    return Rotation.from_euler("x", 90, degrees=True) * Rotation.from_euler("z", target_phase(name, seconds))


def target_pose(name, seconds):
    return [*(TARGET_CENTRES[name] / 1000), *target_rotation(name, seconds).as_quat()]


def initial_speed(depth_m):
    """Spray velocity in m/s after a button depth measured from its seat."""
    return 0.0 if depth_m <= 0.001 else min(8.8, 3.2 + 400.0 * depth_m)
