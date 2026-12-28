"""Calibrated stationary bases, external view and wrist mounts."""
from __future__ import annotations

import math

import numpy as np

from yam_arena import ASSET_DIR
from yam_arena.ik import matrix_to_quat_xyzw
from yam_arena.rig import Camera, Lens, Rig
from yam_arena.urdf import axis_angle_matrix, quat_xyzw_to_matrix

DREAM_YAW = math.pi / 2  # Dream's example frame turned into ours
BASE_Z = 0.75
# Our URDF's chain is Dream's, fitted to 3 um over random joint configurations: our `base` frame sits 9.5 mm
# below Dream's base_link, and Dream's link_6 is our `gripper` link turned 180 deg about z, its origin 0.3 mm
# back along the approach axis.
BASE_BELOW_BASE_LINK = 0.0095
DREAM_BASE_LINKS = {"left": (0.305, 0.24, 0.772), "right": (-0.305, 0.24, 0.772)}  # Dream's example frame
DREAM_DZ = BASE_Z + BASE_BELOW_BASE_LINK - DREAM_BASE_LINKS["left"][2]


def from_dream(p: tuple[float, ...]) -> tuple[float, ...]:
    """A position (x, y[, z]) in Dream's example frame, in ours: (0.24 - y, x[, z - 0.0125])."""
    return (0.24 - p[1], p[0], *(z + DREAM_DZ for z in p[2:]))


def from_calibration(p: tuple[float, float, float]) -> tuple[float, float, float]:
    """A world-fixed position in the calibration's frame (bases at x 0.2525), where Dream's example puts it."""
    return (p[0] - 0.2525, p[1], p[2] + DREAM_DZ)


def _rz(angle: float) -> np.ndarray:
    return axis_angle_matrix(np.array([0.0, 0.0, 1.0]), angle)


def _xyzw(wxyz: tuple[float, float, float, float]) -> np.ndarray:
    w, x, y, z = np.asarray(wxyz, dtype=float) / np.linalg.norm(wxyz)
    return np.array([x, y, z, w])


def _floats(v) -> tuple[float, ...]:
    return tuple(float(x) for x in v)


def aim(direction) -> tuple[float, float, float, float]:
    """The rotation (XYZW) that turns +z onto ``direction``."""
    z = np.asarray(direction, dtype=float) / np.linalg.norm(direction)
    axis = np.cross([0.0, 0.0, 1.0], z)
    s = np.linalg.norm(axis)
    if s < 1e-12:
        return (0.0, 0.0, 0.0, 1.0) if z[2] > 0 else (1.0, 0.0, 0.0, 0.0)
    return _floats(matrix_to_quat_xyzw(axis_angle_matrix(axis / s, math.atan2(s, z[2]))))


BASES = {
    side: _floats(np.array(from_dream(p)) - (0.0, 0.0, BASE_BELOW_BASE_LINK)) for side, p in DREAM_BASE_LINKS.items()
}
LINK6_IN_GRIPPER_ROT = _rz(math.pi)
LINK6_IN_GRIPPER_POS = np.array([0.0, 0.0, -0.000301])

# -- look --------------------------------------------------------------------------------

TABLE_TOP = 0.76 + DREAM_DZ
TABLE_SIZE = (1.10, 1.30, 0.06)
TABLE_CENTER = from_dream((0.0, -0.12, 0.73))
FLOOR_Z = DREAM_DZ
SKY = (0.86, 0.90, 0.915)  # middle of Dream's gradient skybox; its oak.png table and floor are matched in scene.py
LAMP_POS = from_dream((-0.8, 0.2, 2.7))  # Dream's shadow-casting lamp, high on the right of the arms
# Dream renders the arms black with white covers on link2 and link3, whose I2RT meshes it splits into black
# and white parts (assets/yam/dream/, MIT like the other meshes). The parts are in Dream's link frames, which
# are ours with the axes permuted and shifted along our y (fitted like the wrist mounts).
ARM_COLORS = {
    "black": (0.065, 0.07, 0.08),
    "white": (0.94, 0.945, 0.95),
    "engraving": (0.76, 0.77, 0.78),
}
ARM_PARTS_DIR = ASSET_DIR / "dream"
ARM_PART_ROT = np.array([[0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.0, 0.0]])
ARM_PART_POS = {"link2": np.array([0.0, -0.033875, 0.0]), "link3": np.array([0.0, -0.034925, 0.0])}
ARM_PARTS = {
    link: {color: ARM_PARTS_DIR / f"{link}_{color}.stl" for color in ARM_COLORS} for link in ARM_PART_POS
}

# -- cameras -----------------------------------------------------------------------------

CROP_TOP = 60  # Dream and yamlab render 640x480 and keep rows 60:420 (640x360)
TOP_CAM_POS = (0.08600512146949768, -0.008999999612569809, 1.7043205499649048)  # calibration frame
TOP_CAM_WXYZ = (0.68301, 0.18301, -0.18301, -0.68301)
TOP_CAM_K = (392.195617675781, 391.722351074219, 318.389434814453, 237.876312255859)  # fx fy cx cy at 640x480
WRIST_CAM_POS = {"left": (-0.0004, 0.069638, 0.073063), "right": (0.0, 0.069638, 0.072)}  # in link_6
WRIST_CAM_WXYZ = (-0.003227, 0.002817, 0.975619, 0.219430)
WRIST_CAM_K = (390.666, 390.162, 317.526, 236.146)
# Dream's demo view (yam_env.py TOP_CAMERA_LOWER_M, TOP_CAMERA_TILT_UP_DEG): the top camera 15 cm lower and
# pitched 5 deg up about its own x axis, for a closer view of the table.
DEMO_LOWER = 0.15
DEMO_TILT_UP_DEG = 5.0
TOP_CAMS = ("calibrated", "demo")


def lens(k: tuple[float, float, float, float]) -> Lens:
    """A 640x480 calibration's intrinsics, after the 640x360 crop."""
    fx, fy, cx, cy = k
    return Lens(fx, fy, cx, cy - CROP_TOP, 640, 360)


def top_camera(variant: str = "calibrated") -> Camera:
    if variant not in TOP_CAMS:
        raise ValueError(f"top_cam must be one of {TOP_CAMS}, got {variant!r}")
    pos = np.array(from_calibration(TOP_CAM_POS))
    rot = quat_xyzw_to_matrix(_xyzw(TOP_CAM_WXYZ))
    if variant == "demo":
        pos[2] -= DEMO_LOWER
        rot = rot @ axis_angle_matrix(np.array([1.0, 0.0, 0.0]), math.radians(DEMO_TILT_UP_DEG))
    return Camera(_floats(pos), _floats(matrix_to_quat_xyzw(rot)), "opengl", lens(TOP_CAM_K))


def wrist_camera(side: str) -> Camera:
    """The wrist camera in our `gripper` link frame (the calibration gives it in Dream's link_6)."""
    rot = LINK6_IN_GRIPPER_ROT @ quat_xyzw_to_matrix(_xyzw(WRIST_CAM_WXYZ))
    pos = LINK6_IN_GRIPPER_ROT @ np.array(WRIST_CAM_POS[side]) + LINK6_IN_GRIPPER_POS
    return Camera(_floats(pos), _floats(matrix_to_quat_xyzw(rot)), "opengl", lens(WRIST_CAM_K))


def rig(top_cam: str = "calibrated") -> Rig:
    return Rig(
        name=f"station-{top_cam}",
        bases=BASES,
        top_cam=top_camera(top_cam),
        wrist_cams={side: wrist_camera(side) for side in ("left", "right")},
        dream_look=True,
    )
