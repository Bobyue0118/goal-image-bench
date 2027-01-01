"""Dimensions in millimetres. +Y is the twelve o'clock direction on the inclined dial."""

import numpy as np
from scipy.spatial.transform import Rotation

LANES = ("red", "gold", "blue")
TILT = Rotation.from_euler("x", 38, degrees=True)
CENTRE = np.array([-194, 11, 175])
SUBDIAL = ((-76, 0), (0, -73), (76, 0))
KEYS = ((100, 15, 74), (202, 15, 74), (304, 15, 74))
# Independent running starts. Both hands on a channel have the same time base.
OPENING = (3.023, 13.355, 26.671)
FINISH = (7.157, 19.618, 4.886)


def mounting(point):
    return CENTRE + TILT.apply(point)


def orientation(seconds, period):
    return (TILT * Rotation.from_rotvec([0, 0, -2 * np.pi * seconds / period])).as_quat()
