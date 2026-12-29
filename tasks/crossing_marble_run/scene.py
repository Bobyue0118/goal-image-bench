"""The crossing marble run. All workshop dimensions are in mm."""

from math import cos, radians, sin

import numpy as np
import trimesh as tm
from PIL import Image
from workshop import CHERRY, JADE, MAPLE, ORANGE, Piece, hull

from gib.sdk import Scene

Y = -12
A = -53.13010235415598
R = 75
DECK = 98
BALL = 18


def along(u, z=0):
    return (-0.6 * u, Y + 0.8 * u, z, A + 180)


def bend(i, radius, height):
    angle = -(180 - A) * (i + 0.5) / 2
    a = radians(angle)
    return (150 - radius * sin(a), Y - R + radius * cos(a), height, angle)


def portal(scene):
    p = Piece()
    p.block((121, 71, 8), (-87.5, 0, 4), CHERRY)
    p.block((54, 128, 8), (0, 0, 4), CHERRY, 2.5)
    p.block((21, 71, 8), (37.5, 0, 4), CHERRY)
    for s in (-1, 1):
        p.block((44, 20, 78), (0, s * 44, 47), JADE, 2.4)
        for x in (-17, 17):
            p.screw(x, s * 59, 8, 3.3, True)
        for z in (22, 72):
            p.screw(0, s * 54, z, 4)
    p.block((48, 114, 12), (0, 0, 92), JADE, 2.2)
    p.add(scene, "portal", along(0), 0.44, True)


def trestle(scene, i, pos):
    p = Piece()
    for z in (6, 92):
        p.block((48, 56, 12), (0, 0, z), JADE, 2.0)
    p.block((16, 44, 7), (0, 0, 101.5), MAPLE, 0.85)
    for s in (-1, 1):
        p.block((16, 56, 74), (s * 15, 0, 49), CHERRY)
        for side in (-28, 28):
            for z in (23, 75):
                p.screw(s * 15, side, z)
    p.add(scene, ["west", "east"][i], pos, 0.105)


def cradle(p):
    # End-grain maple block with a turned cherry insert. A 20 mm radius
    # seat rises 3.2 mm to a flush exit at the head of the V channel.
    p.block((58, 56, 44), (-55, 0, 30), MAPLE, 0.8)
    corners = [np.arctan2(y, x) for x in (-38, 20) for y in (-28, 28)]
    angles = sorted([*np.linspace(-np.pi, np.pi, 17), *corners])
    seat, rim = [], []
    for a, b in zip(angles, angles[1:]):
        inside, slope, outside = [], [], []
        for theta in (a, b):
            u, v = cos(theta), sin(theta)
            edge = min((20 if u > 0 else 38) / max(abs(u), 1e-9), 28 / max(abs(v), 1e-9))

            def radial(r, z):
                return [(-46 + r * u, r * v, h) for h in (52, z)]

            inside += radial(0, 53.2) + radial(10, 54)
            slope += radial(10, 54) + radial(20, 56.4)
            outside += radial(20, 56.4) + radial(edge, 56.4)
        seat.extend([hull(inside), hull(slope)])
        rim.append(hull(outside))

    p.collision.extend(seat + rim)
    p.wood.extend([(tm.util.concatenate(seat), CHERRY, 0), (tm.util.concatenate(rim), MAPLE, 0)])


def straight(scene, name, pos):
    p = Piece()

    def lane(a, b, h1, h2, z, lip=23):
        p.channel(lambda t, y, h: (a + (b - a) * t, y, h), h1, h2, z, lip)
        for side in (-28, 28):
            for t in (0.12, 0.88):
                p.screw(a + (b - a) * t, side, h1 + (h2 - h1) * t + 8, 2.6)

    def deck(a, b, h1, h2, seat, start=None):
        # A through dado exposes the fit on both sides of the track.
        lane(a, b, h1, h2, 8)
        for x0, x1 in [(a if start is None else start, seat - 12), (seat + 12, b)]:
            p.block((x1 - x0, 56, 8), ((x0 + x1) / 2, 0, 4), CHERRY, 0.8)

    if name == "return_lane":
        lane(-95, 101, 47, 16, 0)
    elif name == "catcher":
        lane(-61, 54, 21.6, 5, 0, 28)
        p.block((10, 56, 39), (59, 0, 19.5), ORANGE, 2.3)
    elif name == "launch_lane":
        cradle(p)
        deck(-26, 80, 56.4, 39, -38, start=-84)
        p.block((16, 54, 10), (88, 0, 13), JADE, 1.1)
    elif name == "bridge":
        # Two projecting lips form the mortise for the other half's tenon.
        p.channel(lambda t, y, h: (-72 + 19 * t, y, h), 36, 33, 21)
        p.block((19, 56, 5), (-62.5, 0, 2.5), MAPLE, 0.9)
        deck(-53, 74, 33, 14, 46)
    mass = dict(return_lane=0.155, catcher=0.075, launch_lane=0.178, bridge=0.115)
    p.add(scene, name, pos, mass[name])


def elbow(scene, i, foot, track):
    z = [67, 38][i]
    hi, lo = [(109, 84), (81, 58)][i]
    name = ["high", "low"][i]
    p = Piece()
    for s in (-1, 1):
        p.block((12, 43, z - 10), (22 * s, 0, (z + 10) / 2), JADE)
    p.block((66, 49, 10), (0, 0, 5), CHERRY, 2.1)
    p.add(scene, name + "_step", foot, [0.040, 0.023][i])

    p = Piece()
    for s in (-1, 1):
        p.block((32, 6, 33), (0, s * 28, 16.5), JADE, 1.1)
        for x in (-9, 9):
            p.screw(x, s * 31, 16.5, 2.7)

    def point(t, y, h):
        a = radians((t - 0.5) * ((180 - A) / 2 - 2.8))
        return ((R + y) * sin(a), (R + y) * cos(a) - R, h)

    # The flat maple sole rests across the two posts.
    p.block((56, 40, 4), (0, -10, 2), MAPLE, 0.7)
    p.channel(point, hi - z, lo - z, 4, 29, curved=True)
    p.add(scene, name, track, [0.140, 0.127][i])


def marble(scene, xyz):
    m = tm.creation.icosphere(subdivisions=4, radius=BALL * 0.001)
    # Thin ivory parallels make the spin legible.
    t = (m.vertices @ np.array([0.6, 0, 0.8])) / (BALL * 0.002) + 0.5
    enamel = np.full((256, 16, 3), [194, 27, 9], dtype="uint8")
    for i in (106, 144):
        enamel[i : i + 6] = [255, 214, 137]
    m.visual = tm.visual.TextureVisuals(uv=np.column_stack((t * 0.1 + 0.5, t)), image=Image.fromarray(enamel))
    v = tm.creation.icosphere(subdivisions=2, radius=BALL * 0.001).vertices
    pieces = [hull(v[(a * v[:, 0] >= 0) & (b * v[:, 2] >= 0)]) for a in (-1, 1) for b in (-1, 1)]
    scene.mesh(
        "marble",
        m,
        xyz=np.asarray(xyz) * 0.001,
        mass=0.018,
        hulls=pieces,
        friction=0.45,
        color=(1, 1, 1),
        roughness=0.22,
    )


START = dict(
    return_lane=(200, -100, 0, 90),
    catcher=(-245, -47, 0, 125),
    west=(-347, 82, 24, 0, 90),
    east=(347, 82, 24, 0, -90),
    high_step=(-115, -112, 0, 0),
    low_step=(108, -262, 0, 0),
    high=(325, -85, 0, -90),
    low=(-40, -214, 0, -180),
    launch_lane=(-105, 96, 0, 0),
    bridge=(105, 96, 0, 0),
    marble=(-193, -190, BALL + 0.1),
)
GOAL = dict(
    return_lane=along(-53, 8),
    catcher=along(113),
    west=(-120, Y, 0, 0),
    east=(120, Y, 0, 0),
    high_step=bend(0, R - 10, 0),
    low_step=bend(1, R - 10, 0),
    high=bend(0, R, 67),
    low=bend(1, R, 38),
    launch_lane=(-82, Y, DECK, 0),
    bridge=(74, Y, DECK, 0),
    marble=(-128, Y, DECK + 53.2 + BALL + 0.06),
)


def setup(label):
    p = START if label == "initial" else GOAL
    scene = Scene(camera=None)
    portal(scene)
    for name in ["return_lane", "catcher", "launch_lane", "bridge"]:
        straight(scene, name, p[name])
    for i in range(2):
        trestle(scene, i, p[["west", "east"][i]])
        name = ["high", "low"][i]
        elbow(scene, i, p[name + "_step"], p[name])
    marble(scene, p["marble"])
    return scene
