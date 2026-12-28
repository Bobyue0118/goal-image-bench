"""Tengwang Pavilion. Joinery dimensions in millimetres."""

from functools import cache

import numpy as np
import trimesh as tm
from craft import Craft
from joinery import KEYS, SOCKETS, timbers
from scipy.spatial.transform import Rotation

from gib.sdk import Camera, Scene

# Part, starting x, y, yaw, destination x, y, z and mass in grams.
PARTS = [
    ("river", 197, 125, -11, 0, -86, 21, 28),
    ("portico", -190, 122, 12, 0, -174, 21, 28),
    ("west", -342, 78, -13, -58, -130, 21, 22),
    ("east", 340, 74, 15, 58, -130, 21, 22),
    ("gallery", -258, -95, -9, 0, -130, 57, 69),
    ("balcony", 243, -108, 14, 0, -130, 94, 52),
    ("attic", -73, 28, -16, 0, -130, 129, 39),
    ("crown", 89, 22, 22, 0, -130, 155, 21),
]
# Main overhang, upper facade, floor and parapet heights, lower plug, top socket.
STOREYS = {
    "gallery": (188, 144, 98, 56, 12, 37, 86, 54, 70, 36),
    "balcony": (158, 116, 78, 42, 11, 35, 0, 0, 54, 32),
    "attic": (132, 96, 68, 30, 9, 26, 0, 0, 45, 18),
}


def block(x, y, z0, z1, w, d, bevel=0):
    b = tm.creation.box(extents=(w, d, z1 - z0))
    if bevel:
        lower = b.vertices[:, 2] < 0
        b.vertices[lower, :2] *= np.array([1 - 2 * bevel / w, 1 - 2 * bevel / d])
    return b.apply_translation((x, y, (z0 + z1) / 2)).apply_scale(0.001)


def shape(name):
    if name == "stone":
        yield block(0, 0, 0, 21, 222, 158)
        for s in (-1, 1):
            for k in (-1, 1):
                yield block(k * 62, s * 67, 21, 27.9, 68, 9)
            if s == 1:
                yield block(0, s * 67, 21, 27.9, 54, 3)
            yield block(0, s * 25, 21, 27, 88, 6)
            yield block(s * 96, 0, 21, 27.9, 6, 131)
        for i in range(7):
            yield block(0, -82 - 5 * i, 0, 21 - 3 * i, 55, 5)
    elif name in ("river", "portico"):
        # Open-ended horizontal mortises, z=11..25. The upper cheek extends
        # to |x|=56 and captures the tongue below it on each cross tie.
        yield block(0, 0, 0, 11, 142, 24)
        yield block(0, 0, 11, 25, 88, 24)
        yield block(0, 0, 25, 32, 112, 24)
    elif name in ("west", "east"):
        outward = 1 if name == "east" else -1
        # The two transverse beams alone carry the roof, 4 mm above the gates.
        yield block(0, 0, 0, 32, 18, 54)
        yield block(0, 0, 32, 36, 16, 52)
        for s in (-1, 1):
            yield block(0, s * 41.5, 14, 20, 23, 29)
            yield block(outward * 6.5, s * 41.5, 20, 32, 10, 29)
    elif name in STOREYS:
        w, d, a, b, f, h, k, key_depth, u, v = STOREYS[name]
        if name not in KEYS:
            yield block(0, 0, -6, 0, k, key_depth, 2)
        for _, *dimensions in timbers(name, h, u, v):
            yield block(*dimensions)
        depth = 12 if name in SOCKETS else 8
        yield block(0, 0, 0, 3, w, d)
        yield block(0, 0, 3, f, a + 22, b + 23, -(d - b - 23) / 2)
        if name != "attic":
            for s in (-1, 1):
                yield block(0, s * (b + 20) / 2, f, f + 6.7, a + 21, 1.7)
                yield block(s * (a + 19) / 2, 0, f, f + 6.7, 1.7, b + 20)
        if name == "gallery":
            yield block(0, -62.5, 4, 18, 22, 15)
        yield block(0, 0, f, h - depth, a, b)
        for s in (-1, 1):
            yield block(0, s * (b + v) / 4, h - depth, h, a, (b - v) / 2)
            yield block(s * (a + u) / 4, 0, h - depth, h, (a - u) / 2, v)
    else:
        yield block(0, 0, -6, 0, 38, 12, 1.5)
        yield block(0, 0, 0, 3, 105, 69)
        yield block(0, 0, 3, 10, 60, 14, -22)
        yield block(0, 0, 10, 23, 60, 14)
        for s in (-1, 1):
            yield block(s * 31, 0, 20, 30, 6, 5)


@cache
def model(name):
    parts = list(shape(name))
    art = Craft()
    if name == "stone":
        core = [block(0, 0, 0, 20, 217, 153)]
        art.stones()
    elif name in ("portico", "river"):
        core = [block(0, 3 if name == "portico" else -3, 0, 32, 87, 14)]
        art.gate(name)
    elif name in ("west", "east"):
        core = [
            block(-2 if name == "east" else 2, 0, 0, 32, 10, 53),
            block(0, 0, 14, 20, 22, 112),
        ]
        art.wing(name)
    elif name in STOREYS:
        w, d, a, b, f, h, k, key_depth, u, v = STOREYS[name]
        core = parts[:2] if name in KEYS else [parts[0]]
        core += [block(0, 0, 0, f - 1, a + 20, b + 20), block(0, 0, f - 1, h - 12, a - 12, b - 12)]
        art.storey(name, STOREYS[name])
    else:
        core = [parts[0], block(0, 0, 0, 4, 75, 37), block(0, 0, 4, 21, 57, 12)]
        art.crown()
    return tm.util.concatenate(core), parts, list(art.surfaces())


def setup(label):
    camera = {
        "initial": Camera((0, -0.82, 0.96), (0, -0.04, 0.025), fx=1540, fy=1540),
        "pavilion": Camera((0.50, -1.69, 0.338), (0, -0.13, 0.085), fx=5070, fy=5070),
        "mortises": Camera((-0.225, -0.445, 0.145), (-0.023, -0.151, 0.039), fx=2030, fy=2030),
        "joinery": Camera((-0.25, -0.54, 0.50), (0, -0.13, 0.029), fx=1860, fy=1860),
        "keyways": Camera((0, -0.123, 0.285), (0, 0.032, 0.033), fx=895, fy=895),
        "underside": Camera((0.032, -0.245, 0.126), (0, 0.036, 0.036), fx=1270, fy=1270),
        "terraces": Camera((0.135, 0.47, 0.316), (0, -0.135, 0.062), fx=1770, fy=1770),
    }[label]
    scene = Scene(camera=camera)
    installed = {
        "initial": 0,
        "mortises": 4,
        "joinery": 4,
        "keyways": 0,
        "underside": 0,
        "terraces": 7,
        "pavilion": 8,
    }[label]
    for i, (name, x, y, r, X, Y, Z, g) in enumerate([("stone", 0, -130, 0, 0, -130, 0, 380)] + PARTS):
        mesh, parts, layers = model(name)
        roll = 0
        if i <= installed:
            x, y, z, r = X, Y, Z, 0
            if label == "mortises" and name == "west":
                x -= 15
        else:
            z = -min(h.bounds[0, 2] for h in parts) * 1000 + 0.05
        if label in ("keyways", "underside") and name in STOREYS:
            # Display the two receivers and the two loose keys on the tabletop.
            if label == "keyways":
                x, y, r = {"gallery": (-92, 32, 0), "balcony": (88, 32, 0), "attic": (-262, -98, 0)}[name]
            elif name != "gallery":
                x, y, r = (-64 if name == "attic" else 59), 35, 90
                roll, z = 180, STOREYS[name][5]
        if label in ("keyways", "underside") and name in ("river", "portico"):
            y, r = 144, 0
        if label in ("keyways", "underside") and name == "crown":
            x, y = 240, -108
        scene.mesh(
            name,
            mesh,
            hulls=parts,
            xyz=np.array([x, y, z]) * 0.001,
            xyzw=Rotation.from_euler("xz", [roll, r], degrees=True).as_quat(),
            mass=g * 0.001,
            friction=0.75,
            fixed=name == "stone",
            color=(0.29, 0.145, 0.088),
        )
        for layer in layers:
            scene.visual(name, **layer)
    return scene
