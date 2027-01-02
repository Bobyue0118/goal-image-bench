"""Card identities and rigid poses. Lengths here are in millimetres."""

import numpy as np
from scipy.spatial.transform import Rotation as R

LENGTH, WIDTH, THICKNESS = 88.9, 63.5, 0.325
MAT = 12.0  # Full thickness of the felt-covered playing board.
TILT = 72.0
PITCH = 67.0
ROW_Y = -85.0

# Left to right on the bottom, the spanning card, then left to right on top.
CARDS = (
    ("7", "hearts"),
    ("2", "spades"),
    ("3", "diamonds"),
    ("8", "clubs"),
    ("5", "hearts"),
    ("9", "spades"),
    ("4", "diamonds"),
)
NAMES = tuple(f"card_{rank}_{suit}" for rank, suit in CARDS)
CHIPS = tuple(f"chip_{i}" for i in range(len(CARDS)))
CHIP_DIAMETER, CHIP_HEIGHT = 39.0, 3.4
BASE_LEGS = (0, 1, 2, 3)
BRIDGE = 4
TOP_LEGS = (5, 6)
# A reproducible, face-up scatter. The angle is the yaw of the long edge.
DEAL = (
    (-209, -85, -21),
    (257, -110, 13),
    (-267, 52, -47),
    (145, 103, 36),
    (12, -193, -34),
    (-134, -179, 64),
    (151, -151, -27),
)


def deal(i):
    """One end rests on the felt, the other overhangs the near rim of a loose chip."""
    x, y, yaw = DEAL[i]
    side = (-1, 1, -1, 1, 1, -1, 1)[i]
    # The point of contact is 21 mm along the underside from the card centre.
    edge = 21.0
    a = np.arcsin(CHIP_HEIGHT / (LENGTH / 2 + edge))
    flat = R.from_euler("z", yaw, degrees=True)
    z = MAT + LENGTH / 2 * np.sin(a) + THICKNESS / 2 * np.cos(a)
    card = np.array([x, y, z]), flat * R.from_euler("y", side * a)
    offset = edge * np.cos(a) + THICKNESS / 2 * np.sin(a) + CHIP_DIAMETER / 2
    chip = np.array([x, y, MAT + CHIP_HEIGHT / 2]) + flat.apply([-side * offset, 0, 0]), flat
    return card, chip


def poses(label):
    """Return the card centres and rotations. Local +z points out of the printed face."""
    if label == "initial":
        return {name: deal(i)[0] for i, name in enumerate(NAMES)}
    if label not in {"goal", "from_left", "from_right"}:
        raise ValueError(f"Unknown layout {label!r}")

    # Account for the thickness at both the inner ridge and the outer foot.
    a = np.deg2rad(TILT)
    span = LENGTH * np.cos(a) + THICKNESS * np.sin(a)
    height = LENGTH * np.sin(a) + THICKNESS * np.cos(a)

    def pair(cx, floor):
        for side in (-1, 1):
            centre = np.array([cx + side * span / 2, ROW_Y, floor + height / 2])
            yield centre, R.from_euler("y", side * TILT, degrees=True)

    level = MAT + height
    bridge = np.array([0, ROW_Y, level + THICKNESS / 2]), R.identity()
    result = [*pair(-PITCH / 2, MAT), *pair(PITCH / 2, MAT), bridge]
    result.extend(pair(0, level + THICKNESS))
    return dict(zip(NAMES, result, strict=True))
