"""Inclined stopwatch, balanced hands and a clear protective crystal."""

from pathlib import Path

import numpy as np
import trimesh as tm
from layout import CENTRE, LANES, SUBDIAL, TILT, mounting, orientation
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
    rim_hulls,
    solid,
    spin,
    stack,
    turned,
)
from scipy.spatial.transform import Rotation


def hand(scene, lane, seconds, sweep):
    name = ("sweep_" if sweep else "seconds_") + LANES[lane]
    if sweep:
        pivot = (0, 0, 10 + 4 * lane)
        length, width, thickness, rear, radius = 158, 4.6, 0.34, 35, 10.8
    else:
        pivot = (*SUBDIAL[lane], 4)
        length, width, thickness, rear, radius = 34, 2.5, 0.42, 11, 4.8

    # Balance the first moment of the entire blade with its circular tail.
    # The colour insert, centre bushing and the tiny painted lines are trim.
    profile = [
        (width, -rear + radius * 0.6),
        (width, length * 0.57),
        (width * 0.68, length * 0.89),
        (0, length),
    ]
    blade = tm.convex.convex_hull(
        [(sign * x, y, z) for sign in (-1, 1) for x, y in profile for z in (-thickness / 2, thickness / 2)]
    )
    weight = place(disc(radius, -0.5, 0.5, n=48), (0, -rear, 0))
    height = blade.volume * blade.center_mass[1] / (rear * weight.volume)
    weight.apply_scale((1, 1, height))
    rotor = stack((blade, weight))
    solid(
        scene,
        name,
        rotor,
        BLACK,
        mounting(pivot),
        0.005 if sweep else 0.0018,
        (blade, weight),
        fixed=False,
        rotation=orientation(seconds, 1 if sweep else 30),
    )

    inlay = blade.copy().apply_scale([0.84, 0.992, 0.72]).apply_translation([0, 0, thickness * 0.76])
    detail(
        scene,
        name,
        PAINT[lane],
        inlay,
        place(disc(radius * 0.92, height / 2, height / 2 + 0.24, 0.08), (0, -rear, 0)),
    )
    if sweep:
        detail(
            scene, name, IVORY, box((1.75, 60, 0.14), (0, 59, 0.43)), box((3.8, 3.2, 0.14), (0, 142, 0.43))
        )
        detail(
            scene,
            name,
            CHROME,
            place(rim(4.9, 6.4, height / 2 + 0.24, height / 2 + 0.51, 0.12, 48), (0, -rear, 0)),
        )
        detail(scene, name, BLACK, place(disc(4.9, height / 2 + 0.24, height / 2 + 0.4), (0, -rear, 0)))
        detail(scene, name, BRASS, disc(10.5 - lane, -1.99, 1.5, 0.6))
        detail(scene, name, NAVY, disc(9.4 - lane, 1.5, 1.92, 0.17))
        if lane == 2:
            detail(scene, name, CHROME, disc(6, 1.92, 3.4, 0.65))
            detail(scene, name, BLACK, place(box((8, 1.7, 0.17), (0, 0, 3.4)), rotation=spin(32)))
    else:
        detail(scene, name, CHROME, disc(4.5, -1.7, 1.1, 0.75))
        detail(scene, name, BLACK, disc(2.4, 1.1, 1.9, 0.3))
        detail(scene, name, IVORY, box((0.85, 15, 0.14), (0, 14.5, 0.53)))


def dial(scene, readings):
    # Face in the local XY plane. The case is a hollow cup, not a solid
    # cylinder extending through the hands. The crystal closes the front.
    body = turned(
        [
            (0, -50),
            (174, -50),
            (180, -47),
            (185, -41),
            (188, -32),
            (188, 8),
            (185, 13),
            (170, 13),
            (170, -1),
            (0, -1),
        ],
        160,
    )
    case = [disc(187, -50, 0, n=64), *rim_hulls(169, 190, 0, 29, 24)]
    solid(scene, "clock", body, NAVY, CENTRE, 3.4, case, rotation=TILT.as_quat())
    print_on(scene, "clock", disc(169.8, -1, 0, n=192), "enamel", (340, 340), 0.46)
    detail(
        scene,
        "clock",
        STEEL,
        rim(185, 189, -28, -25, 0.7, 160),
        rim(185, 189, 4, 8, 1, 160),
        turned([(169, 0), (172, 0), (173, 24), (171, 25), (169, 23), (169, 0)], 160),
    )
    detail(
        scene,
        "clock",
        BLACK,
        rim(186.8, 188.8, -24, -22, 0.5, 160),
        rim(168.5, 170, 0, 21, 0.5, 160),
        disc(11, 0, 7.9, 0.75),
    )
    detail(
        scene,
        "clock",
        CHROME,
        rim(181, 190, 8, 26, 3, 192),
        rim(168.5, 174, 25.6, 28.8, 1.4, 192),
        rim(183, 187, 25.5, 28.6, 1.4, 192),
    )
    detail(scene, "clock", NAVY, rim(173.8, 183.2, 25, 28.2, 0.9, 192))
    detail(scene, "clock", BRASS, rim(174, 175.1, 28, 28.6, 0.25, 192), rim(182, 183, 28, 28.6, 0.25, 192))
    # Alternating knurl and eight slotted fasteners around the retaining ring.
    detail(
        scene,
        "clock",
        STEEL,
        *(place(box((2, 1.5, 11), (0, 189.6, 16)), rotation=spin(t)) for t in np.arange(0, 360, 2.5)),
    )
    screws = [spin(22.5 + 45 * i) for i in range(8)]
    detail(
        scene,
        "clock",
        STEEL,
        *(place(disc(3.4, 28.1, 29.3, 0.5, 28), rot.apply((0, 178.5, 0))) for rot in screws),
    )
    detail(
        scene,
        "clock",
        BLACK,
        *(
            place(box((4.9, 1, 0.16), (0, 0, 29.3)), rot.apply((0, 178.5, 0)), rot * spin(28))
            for rot in screws
        ),
    )

    # The fine print and the chequered flag are applied above the enamel.
    for ink, material in (("blue", NAVY), ("ivory", IVORY)):
        filename = Path(__file__).parent / "assets" / f"legend_{ink}.ply"
        detail(scene, "clock", material, tm.load_mesh(filename, process=False))
    checks = []
    for i in range(10):
        for j in range(3):
            if (i + j) % 2:
                continue
            tile = box((5.6, 5.3, 0.2), ((i - 4.5) * 5.6, (j - 1) * 5.3, 0.11))
            tile.vertices[:, 0] += 0.45 * tile.vertices[:, 1]
            checks.append(place(tile, (0, 100, 0)))
    detail(scene, "clock", NAVY, *checks)

    # Applied hundredths and five-second divisions sit proud of the paint.
    for major, material in ((True, BRASS), (False, IVORY)):
        ticks = []
        for i in range(100):
            if (i % 10 == 0) != major:
                continue
            a, b = (143, 2.8) if i % 5 == 0 else (151, 1.65)
            tick = box((b, 159 - a, 0.45), (0, (a + 159) / 2, 0.23))
            ticks.append(place(tick, rotation=spin(-3.6 * i)))
        detail(scene, "clock", material, *ticks)
    fine = []
    for i in range(100):
        a, b = (131, 1.95) if i % 5 == 0 else (134, 0.87)
        tick = box((b, 138 - a, 0.15), (0, (a + 138) / 2, 0.08))
        fine.append(place(tick, rotation=spin(-3.6 * i)))
    for side in (-1, 1):
        for i in range(4):
            slash = box((3.2, 6.2, 0.2), (0, 0, 0.11))
            place(slash, (side * (56 + 7 * i), 5 * i - 62, 0), spin(39 * side))
            if i == 3:
                detail(scene, "clock", PAINT[0], slash)
            else:
                fine.append(slash)
    detail(scene, "clock", NAVY, *fine)
    for x, y in SUBDIAL:
        ticks = []
        for i in range(1, 30):
            a, b = (27.7, 1.9) if i % 5 == 0 else (30.2, 1.24)
            tick = box((b, 34.2 - a, 0.33), (0, (a + 34.2) / 2, 0.17))
            ticks.append(place(tick, (x, y, 0), spin(-12 * i)))
        detail(scene, "clock", IVORY, *ticks)

    # Raised tenth-second markers and sub-register rims.
    for spec, width, length, z in ((CHROME, 5.8, 11.2, 0.65), (IVORY, 3.1, 8.8, 1.31)):
        detail(
            scene,
            "clock",
            spec,
            *(
                place(box((width, length, 1.28 if z < 1 else 0.15), (0, 122, z)), rotation=spin(t))
                for t in range(0, 360, 36)
            ),
        )
    for lane, (x, y) in enumerate(SUBDIAL):
        detail(scene, "clock", PAINT[lane], place(rim(36.5, 39, 0, 1, 0.36), (x, y, 0)))
        hand(scene, lane, readings[lane], False)
        hand(scene, lane, readings[lane], True)
    detail(scene, "clock", CHROME, *(place(rim(39, 41.2, 0, 1.7, 0.8), (*xy, 0)) for xy in SUBDIAL))
    detail(scene, "clock", STEEL, *(place(disc(5.3, 0, 2.24, 0.38), (*xy, 0)) for xy in SUBDIAL))

    # A coplanar edge band keeps the face normals flat without opening a seam
    # between the two sides of this solid, optically polished lens.
    crystal = turned(
        [
            (0, 22.5),
            (169, 22.5),
            (169.75, 22.5),
            (170, 22.75),
            (170, 25.25),
            (169.75, 25.5),
            (169, 25.5),
            (0, 25.5),
        ],
        160,
    )
    scene.mesh(
        "crystal",
        crystal.apply_scale(0.001),
        xyz=mm(CENTRE),
        xyzw=TILT.as_quat(),
        mass=0.30,
        fixed=True,
        glass_ior=1.47,
        roughness=0.0,
        color=(1, 1, 1),
        hulls=[disc(170, 22.5, 25.5, n=64).apply_scale(0.001)],
    )


def stand(scene):
    """Desktop bench mount. Front connector on the clock's right foot."""
    base = box((392, 239, 18), (0, 0, 14), 22, 3)
    sides = [box((17, 78, 152), (sign * 194, 27, 94), 7, 2) for sign in (-1, 1)]
    axle = Rotation.from_euler("y", 90, degrees=True)
    pivots = [place(disc(27, -14, 14, 2), (sign * 195, 27, 160), axle) for sign in (-1, 1)]
    solid(scene, "cradle", stack((base, *sides, *pivots)), NAVY, (-194, 2, 0), 1.55, (base, *sides, *pivots))
    detail(scene, "cradle", RUBBER, box((386, 235, 3), (0, 0, 6.5), 19, 1))
    detail(
        scene,
        "cradle",
        STEEL,
        box((393, 240, 3), (0, 0, 12.5), 23, 1),
        *(place(disc(21, -2, 2, 1), (sign * 210, 27, 160), axle) for sign in (-1, 1)),
    )
    detail(
        scene, "cradle", BRASS, *(place(disc(12, -2, 2, 1), (sign * 213, 27, 160), axle) for sign in (-1, 1))
    )
