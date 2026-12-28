"""The packet boat. Dimensions in millimetres, measured from the bridge centre."""

import numpy as np
from scipy.spatial.transform import Rotation
from workshop import body, circle, inlay, prism, rect, round_over

from gib.sdk import Camera, Scene

BEECH = "efc78a"
CEDAR = "ab5c38"
OAK = "d39458"
WALNUT = "78452c"
LAGOON = "247fa6"
IVORY = "f8e1b7"
CARMINE = "b93826"
JADE = "497960"
BRASS = "ffcf7c"
INK = "293737"


def disc(x, y, z, r, depth=0.35):
    return prism(circle(x, z, r), depth, y)


def foundation(s):
    bed = [
        (rect(0, 0, 5, 436, 94, 10), WALNUT, 3),
        (rect(0, 0, 12, 428, 88, 4), OAK, 1.6),
        (rect(0, -8, 41, 122, 98, 54), "41828a", 3),
        (rect(0, 9, 78, 60, 30, 20), CEDAR, 1.9),
    ]
    pins = []
    collars = []
    lines = []
    for d in (-1, 1):

        def panel(profile, depth, y=0):
            return prism([(d * x, z) for x, z in profile], depth, y)

        bed.extend(
            [
                (rect(d * 136, 0, 38, 150, 84, 48), WALNUT, 2.5),
                (rect(d * 136, 0, 65, 150, 84, 6), OAK, 1.5),
                (rect(d * 80.5, 0, 83, 39, 64, 30), JADE, 1.3),
                (panel([(100, 68), (185, 68), (100, 145)], 64), JADE, 1.35),
                (
                    panel([(100, 145), (100, 165), (110, 165), (208, 74), (208, 68), (185, 68)], 64),
                    BEECH,
                    1.6,
                ),
            ]
        )
        for sy in (-1, 1):
            lines.append(panel([(114, 153), (203, 70.5), (201, 70), (114, 150.5)], 0.25, sy * 32))
            for x in (74, 197):
                collars.append(disc(x * d, sy * 42, 38, 6.2))
                pins.append(disc(x * d, sy * 42.3, 38, 4.4, 0.55))
            for x, z in ((81, 82), (114, 99), (149, 83)):
                pins.append(disc(x * d, sy * 32, z, 3.5))
    body(s, "bridge", bed)
    rails = []
    for sign in (-1, 1):
        for y in (-18, 18):
            rails.append(
                prism(
                    [(x * sign, z) for x, z in ((111, 164), (206, 75.8), (206, 76.2), (111, 164.4))], 1.3, y
                )
            )
    inlay(s, "bridge", rails, CEDAR)
    inlay(s, "bridge", collars, INK)
    inlay(s, "bridge", pins, BRASS, 0.35)
    inlay(s, "bridge", lines, CEDAR)
    waves = []
    for row, width in enumerate([32, 48, 32]):
        for x in range(-width, width, 2):
            a = 39 + 8 * (row - 1) + 1.5 * np.sin(x * np.pi / 8)
            b = 39 + 8 * (row - 1) + 1.5 * np.sin((x + 2) * np.pi / 8)
            waves.append(prism([(x, a - 1), (x + 2, b - 1), (x + 2, b + 0.15), (x, a + 0.15)], 0.22, -57))
    inlay(s, "bridge", waves, "75b4ad")


def ferry(s, start, stage):
    hull = [(-54, 0), (54, 0), (54, 3), (40, 21.85), (14, 33), (-14, 33), (-40, 21.85), (-54, 3)]
    ship = [
        (prism(hull, 40), LAGOON, 1.25),
        (rect(0, 0, -6, 52, 16, 12), IVORY, 1.2),
        (rect(0, -36, 11, 32, 32, 18), LAGOON, 2.1),
    ]
    pos = (0, -146, 20) if start else ((0, 0, 100) if stage else (0, -31, 101))
    body(s, "packet", ship, pos, 0 if start or stage else 180, 0.058, 0.32, roll=-90 if start else 0)
    stripe = [rect(0, 20, 4, 96, 0.35, 1.45)]
    windows = []
    frames = []
    for d in (-1, 1):
        for x in (-17, 0, 17):
            windows.append(round_over(rect(x, d * 8, -6, 12, 0.46, 6), 0.18))
        stripe.append(rect(d * 32, -20, 4, 31, 0.35, 1.45))
        for x in (24, 37):
            frames.append(disc(x * d, -20, 11, 3.45))
            windows.append(disc(x * d, -20.2, 11, 2.35))
    # A painted lifebuoy on the paddle box.
    patches = [disc(0, -52, 11, 7)]
    for a in range(0, 360, 90):
        u = np.deg2rad(np.linspace(a - 23, a + 23, 12))
        patches.append(prism([(0, 11), *zip(7 * np.cos(u), 11 + 7 * np.sin(u))], 0.16, -52.34))
    stripe.append(disc(0, -52.20, 11, 7, 0.16))
    windows.append(disc(0, -52.47, 11, 4, 0.2))
    inlay(s, "packet", patches, CARMINE)
    inlay(s, "packet", frames, BRASS, 0.35)
    inlay(s, "packet", windows, INK)
    inlay(s, "packet", stripe, IVORY)


def masonry(s, start, stage):
    for sign, prefix in [(-1, "west"), (1, "east")]:
        springer = [(62, 98), (100, 98), (100, 165), (72, 165), (42, 123)]
        haunch = [(42, 123), (72, 165), (26, 165), (14, 135)]
        for tag, profile, cx, cz, paint, tilt, home in [
            ("springer", springer, 75, 131, BEECH, 0, (142, -148)),
            ("haunch", haunch, 42, 144, CEDAR, -23.19859051, (137, 118)),
        ]:
            points = [((x - cx) * sign, z - cz) for x, z in profile]
            m = prism(points, 54)
            a = tilt * sign if start else 0
            z0 = -Rotation.from_euler("y", a, degrees=True).apply(m.vertices)[:, 2].min()
            dx = 1.09375 if stage and tag == "haunch" else 0
            pos = (sign * home[0], home[1], z0) if start else (sign * (cx - dx), 0, cz - dx * 1.4)
            name = prefix + "_" + tag
            yaw = sign * (38 if tag == "springer" else -35) if start else 0
            body(s, name, [(m, paint, 1.15)], pos, a, m.volume * 5.3e-7, yaw=yaw)
            line = (
                [(64, 102), (45, 126), (46, 127.4), (66, 102)]
                if tag == "springer"
                else [(17, 139), (42, 128.25), (43, 129.7), (18, 140.45)]
            )
            band = [prism([((x - cx) * sign, z - cz) for x, z in line], 0.3, y) for y in (-27, 27)]
            tone = CEDAR if tag == "springer" else OAK
            a, b = (73, 99) if tag == "springer" else (27, 71)
            band.extend(rect(sign * ((a + b) / 2 - cx), y, 165 - cz, b - a, 1.3, 0.25) for y in (-18, 18))
            inlay(s, name, band, tone)
    key = prism([(-14, -15), (14, -15), (26, 15), (-26, 15)], 54)
    body(s, "keystone", [(key, CARMINE, 1.15)], (-44, 115, 15) if start or stage else (0, 0, 150), mass=0.036)
    inlay(s, "keystone", [disc(0, y, 0, 9.25) for y in (-27, 27)], BRASS, 0.35)
    inlay(s, "keystone", [disc(0, y, 0, 8.3) for y in (-27.22, 27.22)], INK)
    inlay(s, "keystone", [rect(0, y, 15, 50, 1.3, 0.25) for y in (-18, 18)], OAK)
    star = []
    for i in range(8):
        a = np.pi * i / 4
        p = np.array([[0, 7.8 if i % 2 == 0 else 5], [1.0, 2.4], [-1.0, 2.4], [0, 0]])
        p = p @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
        star.extend([prism(p, 0.22, y) for y in (-27.49, 27.49)])
    inlay(s, "keystone", star, BRASS, 0.30)


def coupe(s, parked):
    profile = [
        (-38, 9),
        (38, 9),
        (38, 20),
        (32, 25),
        (22, 26),
        (14, 39),
        (-10, 39),
        (-22, 28),
        (-34, 25),
        (-38, 20),
    ]
    car = [(prism(profile, 30), CARMINE, 3.6)]
    trim = []
    hubs = []
    glass = []
    for d in (-1, 1):
        for x in (-23, 23):
            car.append((prism(circle(x, 10, 10, 36), 7, d * 18), INK, 1.1))
            trim.append(disc(x, d * 21.5, 10, 7.25))
            hubs.append(disc(x, d * 21.8, 10, 4.3, 0.44))
            glass.append(disc(x, d * 22, 10, 1.55))
        for window in [[(-17, 28), (-9, 36), (-1, 36), (-1, 28)], [(2, 28), (2, 36), (12, 36), (17, 28)]]:
            glass.append(round_over(prism(window, 0.35, d * 15), 0.15))
        trim.append(rect(0, d * 15, 22, 61, 0.45, 1.4))
        hubs.append(rect(-6, d * 15, 25, 7, 0.48, 1.25))
    body(s, "coupe", car, (44, 115, 0) if parked else (0, 0, 165), mass=0.039)
    inlay(s, "coupe", glass, INK)
    inlay(s, "coupe", trim, IVORY)
    inlay(s, "coupe", hubs, BRASS, 0.35)


def setup(label: str) -> Scene:
    # Only goal views use close-ups. The initial scene also drives live observations.
    cameras = {
        "initial": None,
        "centering": Camera([-0.076, -0.66, 0.19], [0, 0, 0.091], fx=1730, fy=1730),
        "crossing": Camera([0.08, -0.46, 0.73], [0, 0, 0.07], fx=2010, fy=2010),
        "profile": Camera([0, -0.745, 0.105], [0, 0, 0.102], fx=1930, fy=1930),
    }
    s = Scene(camera=cameras[label])
    stage = label == "centering"
    start = label == "initial"
    foundation(s)
    ferry(s, start, stage)
    masonry(s, start, stage)
    coupe(s, start or stage)
    return s
