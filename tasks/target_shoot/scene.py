"""A polished three-wheel rolling target range with a depth-controlled spray gun."""

import numpy as np
import trimesh as tm
from layout import (
    BALL_RADIUS,
    BUTTON,
    GOAL_TIME,
    NOZZLE,
    TARGET_CENTRES,
    TARGET_RADIUS,
    TARGETS,
    target_rotation,
)
from parts import (
    BLACK,
    BRASS,
    CHROME,
    IVORY,
    NAVY,
    PAINT,
    RUBBER,
    STEEL,
    box,
    detail,
    disc,
    mm,
    place,
    print_on,
    rim,
    solid,
    turned,
)
from scipy.spatial.transform import Rotation

from gib.sdk import Camera, Scene

TARGET_SPECS = {
    "red": ("#c92930", 0),
    "gold": ("#e6a122", 1),
    "blue": ("#1675cf", 2),
}


def floor(scene):
    pad = box((920, 560, 5), (0, 0, 2.5), 38, 1.3)
    solid(scene, "range_mat", pad, RUBBER, (0, 0, 0), 1.3, [pad])
    print_on(scene, "range_mat", box((918, 558, 0.35), (0, 0, 4.9), 37, 0.12), "mat", (920, 560), 0.9)


def target_rig(scene):
    back = box((438, 34, 250), (202, 194, 126), 8, 2.2)
    solid(scene, "target_frame", back, NAVY, (0, 0, 0), 2.0, [back])
    detail(scene, "target_frame", STEEL, box((430, 7, 224), (202, 174, 126), 4, 0.8))
    detail(scene, "target_frame", BLACK, box((420, 3, 214), (202, 169, 126), 2, 0.4))
    for x in (92, 202, 312):
        detail(
            scene,
            "target_frame",
            BRASS,
            *(
                place(
                    disc(4.5, 0, 4, 0.6, 32),
                    (x - 202, -18, z - 126),
                    Rotation.from_euler("x", 90, degrees=True),
                )
                for z in (42, 208)
            ),
        )
        detail(scene, "target_frame", CHROME, box((7, 40, 206), (x - 202, -21, 126), 2, 0.7))


def target(scene, name, seconds):
    x, y, z = TARGET_CENTRES[name]
    phase = target_rotation(name, seconds)
    face = disc(TARGET_RADIUS, -7, 7, 2.2, 96)
    solid(
        scene,
        "target_" + name,
        face,
        TARGET_SPECS[name] and PAINT[TARGET_SPECS[name][1]] or PAINT[0],
        (x, y, z),
        0.72,
        [disc(TARGET_RADIUS - 2, -7, 7, 1.5, 64)],
        rotation=phase.as_quat(),
        fixed=False,
    )
    print_on(
        scene,
        "target_" + name,
        disc(TARGET_RADIUS - 2.0, 7.05, 7.2, 0.7, 128),
        "target_" + name,
        (2 * TARGET_RADIUS, 2 * TARGET_RADIUS),
        0.28,
    )
    detail(
        scene,
        "target_" + name,
        CHROME,
        rim(TARGET_RADIUS - 5, TARGET_RADIUS - 1, 7.0, 9.0, 0.7, 96),
        place(disc(4.5, 8.8, 10.4, 0.8, 48), (0, 0, 0)),
    )
    detail(scene, "target_" + name, BLACK, disc(3.1, 10.2, 11.2, 0.4, 48))


def spray_gun(scene):
    # A fixed chrome barrel points at the centre of the gold wheel. The ball
    # begins just inside its muzzle and is propelled only after the button stroke.
    barrel_rot = Rotation.from_euler("x", 90, degrees=True)
    tube = disc(12, -20, 20, 1.2, 64)
    solid(scene, "spray_gun", tube, STEEL, NOZZLE, 1.2, [tube], rotation=barrel_rot.as_quat())
    detail(scene, "spray_gun", BLACK, place(rim(8.5, 12.3, -20.4, -18.8, 0.7, 64), rotation=barrel_rot))
    detail(scene, "spray_gun", BRASS, place(rim(10.5, 13.5, 14, 18, 0.8, 64), rotation=barrel_rot))
    detail(scene, "spray_gun", CHROME, place(disc(8.5, -21.0, -20.0, 0.7, 48), rotation=barrel_rot))


def controls(scene, initial):
    px, py = BUTTON[:2]
    plate = box((176, 122, 36), (px, py, 31), 10, 2)
    solid(scene, "control_panel", plate, NAVY, (0, 0, 0), 1.5, [plate])
    detail(scene, "control_panel", STEEL, box((168, 114, 4), (px, py, 50), 5, 0.8))
    print_on(scene, "control_panel", box((158, 84, 1.8), (px, py, 52.3), 4, 0.5), "panel", (176, 122), 0.42)
    cap = turned([(0, -8), (21, -8), (24, -5), (24, 5), (21, 8), (0, 8)], 64)
    button_xyz = BUTTON.copy()
    if not initial:
        button_xyz[2] -= 3
    solid(scene, "button", cap, PAINT[1], button_xyz, 0.085, [cap], fixed=False)
    detail(scene, "button", BLACK, rim(23.5, 25.5, -5.5, -4.1, 0.5, 64))
    detail(scene, "button", CHROME, rim(18, 20, 7.7, 9.1, 0.45, 64))
    detail(scene, "control_panel", BLACK, place(rim(28, 34, 50.5, 53.0, 1.0, 64), (px, py + 7, 0)))


def projectile(scene, initial):
    sphere = tm.creation.icosphere(subdivisions=3, radius=BALL_RADIUS)
    hull = tm.creation.icosphere(subdivisions=1, radius=BALL_RADIUS)
    start = NOZZLE + np.array([0, 28, 0])
    if not initial:
        start = TARGET_CENTRES["gold"] + np.array([0, -8, 0])
    solid(scene, "projectile", sphere, PAINT[0], start, 0.018, [hull], fixed=False)
    stripe = tm.creation.torus(major_radius=5.5, minor_radius=0.55, major_segments=48, minor_segments=10)
    detail(scene, "projectile", IVORY, stripe)


def cable(scene):
    points = np.array([[186, 30, 12], [184, 32, 12], [160, 30, 12], [126, 25, 12], [100, 15, 12]], float)
    scene.rope(
        "gun_cable",
        mm(points),
        radius=0.004,
        node_mass=0.0014,
        pinned=(0, len(points) - 1),
        color=(36, 45, 52),
    )


def setup(label: str) -> Scene:
    initial = label == "initial"
    seconds = 0.0 if initial else GOAL_TIME
    camera = None
    if label == "range":
        focus = mm(np.array([202, 70, 126]))
        camera = Camera(eye=tuple(mm(np.array([202, -300, 170]))), target=tuple(focus), up=(0, 0, 1))
    scene = Scene(camera=camera, solver_substeps=2)
    floor(scene)
    target_rig(scene)
    for name in TARGETS:
        target(scene, name, seconds)
    spray_gun(scene)
    controls(scene, initial)
    projectile(scene, initial)
    cable(scene)
    return scene
