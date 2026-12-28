import finish
import numpy as np
import trimesh as tr
from scipy.spatial.transform import Rotation as R

from gib.sdk import Camera, Scene

T = 22
H = 16
Y = -101
A = 117
B = 14
W = (25, 48, 59, 59, 48, 25)
LAYOUT = (
    (-26, -264, 2, 6),
    (27, 65, 2, -7),
    (-26, -264, 1, 6),
    (27, 65, 1, -7),
    (-26, -264, 0, 6),
    (27, 65, 0, -7),
)
BALL = 27.0


def mm(x):
    return np.array(x) * 0.001


def slab(p, h):
    return tr.creation.box(extents=mm(h)).apply_translation(mm(p))


def solid(p):
    return tr.convex.convex_hull(mm(p))


def tenon(x, z):
    return solid(
        [(x + i * r, j * r, z + h) for r, h in ((5, 0), (5, 6), (2.8, 10)) for i in (-1, 1) for j in (-1, 1)]
    )


def stave(i):
    c, feet, pins = [], [], []
    for x in (-A, A):

        def w(z):
            return (72**2 - ((i - 3) * T + z) ** 2) ** 0.5

        for d in (-1, 1):
            c.append(
                solid(
                    [
                        (x + b, d * r, z)
                        for b in [-12.5, 12.5]
                        for z, k in [(1.1, 11), (5, 7.5), (11, 7.5)]
                        for r in [k, w(z)]
                    ]
                )
            )
            c.append(
                solid(
                    [
                        (x + d * b, r, z)
                        for z, k in [(1.1, 11), (5, 7.5), (11, 7.5)]
                        for b in [k, 12.5]
                        for r in [-11, 11]
                    ]
                )
            )
            feet.append(
                solid([(x + b, d * (23 + r), z) for r, z in ((-4, 1.1), (0, 0), (4, 1.1)) for b in (-6, 6)])
            )
            c.append(feet[-1])
        c.append(solid([(x + b, r * w(z), z) for b in [-B, B] for z in [11, 16, T] for r in [-1, 1]]))
        if i < 5:
            pins.append(tenon(x, T))
            c.append(pins[-1])
    for y in (-W[i], W[i]):
        rod = tr.creation.cylinder(radius=0.0059, height=0.206, sections=20)
        c.append(
            rod.apply_transform(tr.transformations.rotation_matrix(np.pi / 2, [0, 1, 0])).apply_translation(
                mm([0, y, 11])
            )
        )
    return c, feet, pins


def setup(label):
    eye, z, f = {
        "initial": ((0.006, -0.655, 0.915), 0.021, 1360),
        "rattle": ((0.331, -0.810, 0.400), 0.069, 2470),
        "reverse": ((0.0, 0.53, 0.25), 0.073, 2400),
        "before_closing": ((0.173, -0.45, 0.615), 0.059, 1625),
    }[label]
    s = Scene(Camera(eye, (0, Y * 0.001, z), fx=f, fy=f))
    c = [slab((0, 0, H / 2), (288, 88, H))] + [tenon(x, H) for x in (-A, A)]
    finish.plinth(s, c, Y)
    for i, (x, y, k, angle) in enumerate(LAYOUT):
        c, feet, pins = stave(i)
        if label != "initial" and (label != "before_closing" or i < 4):
            p = (0, Y, H + i * T)
            angle = 0
        else:
            p = (x, y, k * (T + 0.02))
        s.mesh(
            f"frame{i}",
            finish.frame_mesh(i, A, W[i]),
            xyz=mm(p),
            xyzw=R.from_euler("z", angle, degrees=True).as_quat(),
            mass=[0.066, 0.085, 0.094, 0.094, 0.085, 0.066][i],
            friction=0.55,
            hulls=c,
            color=(1, 1, 1),
            roughness=0.36,
        )
        finish.hardware(s, f"frame{i}", A, W[i], i, pins)
        s.visual(f"frame{i}", tr.util.concatenate(feet), **finish.DARK)
    for i, d in enumerate((-1, 1)):
        p = (
            (d * 205, -112, BALL + 0.2)
            if label == "initial"
            else (d * 51, Y, H + 11 + ((BALL + 5.9) ** 2 - W[0] ** 2) ** 0.5)
        )
        v = tr.creation.icosphere(2, (BALL + 0.2) * 0.001).vertices
        hulls = [
            tr.convex.convex_hull(v[(v[:, 0] * a >= 0) & (v[:, 2] * b >= 0)])
            for a in (-1, 1)
            for b in (-1, 1)
        ]
        s.mesh(
            f"ball{i}",
            finish.beech(i),
            xyz=mm(p),
            mass=0.05,
            friction=0.45,
            hulls=hulls,
            color=(1, 1, 1),
            roughness=0.32,
        )
    return s
