"""A three-lane racing stopwatch with one latching stop switch per lane."""

import numpy as np
from instrument import dial, stand
from layout import FINISH, KEYS, LANES, OPENING, TILT, mounting
from parts import (
    BLACK,
    BRASS,
    CHROME,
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
    rim_hulls,
    solid,
    spin,
    turned,
)
from scipy.spatial.transform import Rotation

from gib.sdk import Camera, PoseMap, Scene


def floor(scene):
    pad = box((920, 560, 5), (0, 0, 2.5), 38, 1.3)
    solid(scene, "pit_mat", pad, RUBBER, (0, 0, 0), 1.3, [pad])
    print_on(scene, "pit_mat", box((918, 558, 0.35), (0, 0, 4.89), 37, 0.12), "twill", (920, 560), 0.92)


def console(scene, initial):
    case = box((346, 207, 49), (0, 0, 29.5), 21, 5)
    collars = [place(wedge, (x - 202, 0, 0)) for x, _, _ in KEYS for wedge in rim_hulls(29, 37, 54, 64, 16)]
    solid(scene, "console", case, NAVY, (202, 15, 0), 1.8, [case, *collars])
    detail(scene, "console", RUBBER, box((339, 201, 6), (0, 0, 8), 19, 2))
    detail(scene, "console", STEEL, box((347, 208, 3), (0, 0, 42), 21, 1))
    detail(scene, "console", BLACK, box((346.5, 207.5, 1.6), (0, 0, 45), 20, 0.55))
    print_on(scene, "console", box((340, 201, 2), (0, 0, 53.2), 18, 0.7), "switchplate", (346, 207), 0.43)
    for sign in (-1, 1):
        bolts = [(x, sign * 83, 0) for x in (-150, 150)]
        detail(scene, "console", CHROME, *(place(disc(5, 54, 55.8, 0.6, 32), p) for p in bolts))
        detail(scene, "console", BLACK, *(place(disc(2.7, 55.8, 55.9, n=6), p, spin(15)) for p in bolts))

    for i, (lane, seat) in enumerate(zip(LANES, KEYS, strict=True)):
        x = seat[0] - 202
        detail(
            scene,
            "console",
            BLACK,
            place(disc(37, 54, 54.45), (x, 0, 0)),
            place(rim(28.5, 37.8, 54.45, 64, 1.5), (x, 0, 0)),
            place(disc(19, 54.45, 64.6, 1.3), (x, 0, 0)),
        )
        detail(scene, "console", CHROME, place(rim(30.5, 36.5, 63, 65, 0.9), (x, 0, 0)))
        detail(scene, "console", PAINT[i], place(rim(32.5, 34.5, 65, 65.48, 0.23), (x, 0, 0)))
        name = "key_" + lane
        cap = turned(
            [
                (0, -9),
                (24, -9),
                (26.5, -7.5),
                (27, -6.5),
                (27, 4.3),
                (26.6, 6.1),
                (25.5, 7.6),
                (23.7, 8.7),
                (21, 9),
                (0, 9),
            ]
        )
        key = np.subtract(seat, (0, 0, 0 if initial else 3))
        solid(scene, name, cap, PAINT[i], key, 0.075, [cap], fixed=False)
        detail(scene, name, BLACK, rim(26.9, 27.2, -5, -3.8, 0.1))
        detail(scene, name, PAINT[i], rim(19.6, 20.2, 9, 9.25, 0.18))

        # A tilted axle supplies a translation reference independent of its
        # twist. The indicator follows the mechanical position of the key.
        register = "seconds_" + lane
        normal = TILT.apply((0, 0, 1))
        height = (mm(seat) - scene.objects[register]["xyz"]) @ normal
        level = PoseMap(name, register, "translation", (0, 0, 1), (height - 0.0015 * normal[2],), (2.4, 0))
        led = "lamp_" + lane
        bezel = box((43, 14, 3), (0, 0, 0), 6, 1)
        solid(scene, led, bezel, BLACK, (seat[0], 77, 55.5), 0.012, [bezel])
        lens = box((34, 8, 1), (0, 0, 1.8), 3.6, 0.38).apply_scale(0.001)
        scene.light(
            led,
            xyz=(0, 0, 0.0023),
            xyzw=(1, 0, 0, 0),
            radius=0.0035,
            color=((1, 0.06, 0.02), (1, 0.55, 0.01), (0.01, 0.48, 1))[i],
            intensity=level,
            surface=(lens, (0.04, 0.045, 0.045)),
        )


def signal_lead(scene):
    # Cord centreline is supported by the 5 mm rubber pad. The outermost
    # nodes are captured at the exit of each moulded strain relief.
    for name, x, y, reach in (("cradle", -98, -117.5, 22.5), ("console", 202, -88.5, 51.5)):
        local_x = x - (-194 if name == "cradle" else 202)
        local_y = y - (2 if name == "cradle" else 15)
        bend = Rotation.from_euler("x", 90, degrees=True)

        def boot(r, a, b):
            return place(disc(r, a, b, 0.4, 32), (local_x, local_y, 10), bend)

        detail(
            scene,
            name,
            BLACK,
            boot(6, -3, reach),
            *(boot(6.8, t, t + 1.2) for t in np.arange(reach - 14, reach - 1, 3)),
        )
        detail(scene, name, BRASS, boot(7.8, 1, 6))
    t = np.linspace(0, np.pi, 25)
    wire = np.column_stack((52 - 150 * np.cos(t), -140 - 103 * np.sin(t), np.full(len(t), 9)))
    scene.rope("signal", mm(wire), radius=0.004, node_mass=0.0014, pinned=(0, len(t) - 1), color=(44, 49, 55))


def setup(label: str) -> Scene:
    camera = None
    if label == "dial":
        focus = mm(mounting((0, 0, 10)))
        camera = Camera(
            eye=tuple(focus + TILT.apply((0, 0, 0.64))), target=tuple(focus), up=tuple(TILT.apply((0, 1, 0)))
        )
    scene = Scene(camera=camera, solver_substeps=2)
    floor(scene)
    stand(scene)
    dial(scene, OPENING if label == "initial" else FINISH)
    console(scene, label == "initial")
    signal_lead(scene)
    return scene
