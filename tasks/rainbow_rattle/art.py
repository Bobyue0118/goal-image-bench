"""Satin wood finishes. All profiles and texture coordinates below use millimetres."""

from functools import lru_cache
from pathlib import Path

import numpy as np
import trimesh as tr
from PIL import Image
from scipy.spatial import Delaunay

FORK_X = 103
WALNUT = dict(color=(0.41, 0.21, 0.12), roughness=0.43)
BRASS = dict(color=(0.87, 0.69, 0.39), metallic=0.85, roughness=0.32)


@lru_cache
def texture(species, dye=None):
    with Image.open(Path(__file__).parent / "assets" / f"{species}.jpg") as image:
        if dye is None:
            return image.convert("RGB")
        grain = np.asarray(image, dtype="f")[:, :, None] / 169
        return Image.fromarray(np.rint(grain * dye).clip(0, 255).astype("uint8"))


def coat(mesh, u, v, image):
    mesh.visual = tr.visual.TextureVisuals(uv=np.column_stack((u, v)), image=image)
    return mesh


def walnut(mesh):
    x, y, z = mesh.vertices.T * 1000
    return coat(mesh, 0.5 + (x + 0.18 * z) / 288, 0.5 + (y + 0.77 * z - 16) / 126, texture("walnut"))


def turned(profile):
    return tr.creation.revolve(np.array(profile) * 0.001, sections=96)


def inlay(r, width):
    # Veneer lines on the outer face. The opposite face retains the twelve open sockets.
    return tr.creation.annulus(
        (r - width) * 0.001, r * 0.001, height=0.00012, sections=144
    ).apply_translation((0, 0, 0.0125))


def disc(mesh, sign):
    x, y, z = mesh.vertices.T * 1000
    r = np.hypot(x, y)
    journal = r < 13
    # A single UV atlas preserves the entire closed wheel and spindle mesh for inertia.
    u = (0.5 + sign * x / 185) * 7 / 9
    v = 0.5 + (y + 0.64 * z) / 185
    u[journal] = 8 / 9 + (x[journal] + 0.6 * y[journal]) / 54 * 2 / 9
    v[journal] = 0.5 + (z[journal] - 35 + 0.19 * y[journal]) / 186
    normals = mesh.vertex_normals.copy()
    # Broad flat faces should not inherit the steep normals of the counterbores.
    flat = (np.abs(z) > 12.49) & ~journal
    normals[flat, :2] = 0
    normals[flat, 2] = np.sign(z[flat])
    # Use radial normals on the long spindle and straight bore walls. End-cap
    # normals should not tilt the shaft or its contact shadow over its full length.
    shaft = journal & np.isclose(r, 12)
    normals[shaft] = tr.unitize(np.column_stack((x[shaft], y[shaft], np.zeros(shaft.sum()))))
    bore = np.isclose(z, -8) | np.isclose(z, 4.5)
    normals[bore, 2] = -0.15
    normals[bore] = tr.unitize(normals[bore])
    rim = np.isclose(r, 80.5)
    normals[rim, 2] = 0
    normals[rim] = tr.unitize(normals[rim])
    normals[journal & np.isclose(z, z.max())] = (0, 0, 1)
    mesh.vertex_normals = normals
    return coat(mesh, u, v, texture("maple"))


def stave(mesh, color, index):
    x, y, z = mesh.vertices.T * 1000
    # Keep the shaft radial and blend the small roundover into the flat end.
    shaft = np.column_stack((x, y, np.zeros_like(z)))
    for level, slope in ((76.65, 0.53), (76.05, 0.85)):
        edge = np.isclose(np.abs(z), level)
        shaft[edge, 2] = np.hypot(x[edge], y[edge]) * np.sign(z[edge]) / slope
    caps = np.isclose(np.abs(z), np.abs(z).max())
    shaft[caps] = 0
    shaft[caps, 2] = np.sign(z[caps])
    mesh.vertex_normals = tr.unitize(shaft)
    angle = index * 2.4
    grain = x * np.cos(angle) + y * np.sin(angle)
    dye = tuple(np.rint(255 * np.asarray(color) ** (1 / 2.2)).astype(int))
    return coat(mesh, 0.5 + z / 172, 0.5 + (grain + 3 * (index % 5 - 2)) / 36, texture("dye", dye))


def marble(mesh, sign):
    x, y, z = mesh.vertices.T * 1000
    mesh.vertex_normals = tr.unitize(mesh.vertices)
    return coat(mesh, 0.5 + sign * x / 71, 0.5 + (z + sign * 0.48 * y) / 71, texture("beech"))


def arc(x, y, r, a, b):
    theta = np.linspace(a, b, 8) * (np.pi / 2)
    return np.column_stack((x + r * np.cos(theta), y + r * np.sin(theta)))


def bevel(outline, half, radius):
    # Loft the fillet along the perimeter, then cap the concave profile at both ends.
    theta = np.linspace(0, np.pi / 2, 5)
    inset = radius * (1 - np.cos(theta))
    height = half - radius + radius * np.sin(theta)
    layers = [
        np.column_stack((xy, np.full(len(xy), z)))
        for d, z in zip(inset, height, strict=True)
        for xy in [outline(d)]
    ]
    xyz = np.vstack([a * [1, 1, -1] for a in layers[::-1]] + layers)
    xy = layers[-1][:, :2]
    n = len(xy)
    tris = Delaunay(xy).simplices
    # Odd winding by horizontal ray crossings excludes the open U.
    u, v = xy[tris].mean(axis=1).T[:, :, None]
    x, y = xy.T
    dx, dy = (np.roll(xy, -1, axis=0) - xy).T
    crossings = ((v > y) != (v > y + dy)) & ((u - x) < (v - y) * dx / np.where(dy == 0, 1, dy))
    caps = tris[crossings.sum(axis=1) % 2 == 1]
    i = np.arange(len(xyz) - n)
    j = i + 1 - n * ((i + 1) % n == 0)
    faces = np.vstack(
        [caps[:, ::-1], caps + len(i), np.column_stack((i, j, i + n)), np.column_stack((j, j + n, i + n))]
    )
    mesh = tr.Trimesh(xyz * 0.001, faces, process=False)
    if not mesh.is_volume:
        raise ValueError("Invalid bevel profile")
    return mesh


def plinth(d):
    return np.vstack(
        [
            arc(x, y, 6 - d, i, i + 1)
            for i, (x, y) in enumerate([(128, 40), (-128, 40), (-128, -40), (128, -40)])
        ]
    )


def fork(d):
    # Above 140 mm each side flares 6 mm over the last 14 mm of the guide.
    slope = np.arctan2(6, 14)
    turn = slope * 2 / np.pi
    lip = 21 + 1.6 * np.tan(np.pi / 4 - slope / 2)
    start = 140 - 4 * np.tan(slope / 2)
    side = np.vstack(
        [
            arc(28, 27, 3 - d, -1, 0),
            arc(26, 149, 5 - d, 0, 1),
            arc(lip, 152.4, 1.6 - d, 1, 2 - turn),
            arc(19, start, 4 - d, 2 - turn, 2),
            arc(12, 115, 3 + d, 0, -1),
        ]
    )
    return np.vstack([side, side[::-1] * [-1, 1]])


def stand(scene, name):
    # Two machined maple forks, with a pair of flush walnut cross pins at each foot.
    cheek = bevel(fork, 11, 1.2)
    cheek.vertices = cheek.vertices[:, [2, 0, 1]]
    cheeks, pins = [], []
    for sign in (-1, 1):
        part = cheek.copy().apply_translation((FORK_X * sign * 0.001, 0, 0))
        cheeks.append(part)
        for p in (-16, 16):
            pin = tr.creation.cylinder(radius=0.004, height=0.02214, sections=48)
            pin.apply_transform(tr.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))
            pins.append(pin.apply_translation((FORK_X * sign * 0.001, 0.001 * p, 0.041)))
    pair = tr.util.concatenate(cheeks)
    x, y, z = pair.vertices.T * 1000
    u = (0.5 + (z - 89) / 185) * 7 / 9
    v = 0.5 + (y + 0.62 * (x - np.sign(x) * FORK_X) + 39 * np.sign(x)) / 185
    scene.visual(name, coat(pair, u, v, texture("maple")), roughness=0.39)
    scene.visual(name, tr.util.concatenate(pins), **WALNUT)


def body(scene, name, mesh, *, color, **options):
    # Keep the original collision meshes, poses, mass and inertial geometry of every moving part.
    mesh = mesh.copy()
    if name == "stand":
        mesh = walnut(bevel(plinth, 12, 1.8).apply_translation((0, 0, 0.012)))
    elif name in ("jig", "rest"):
        h = 1000 * options["hulls"][0].bounds[1, 2]
        mesh = walnut(
            turned(
                [
                    (14.2, 0),
                    (30, 0),
                    (31, 1),
                    (31, h - 1.4),
                    (30.65, h - 0.56),
                    (29.6, h),
                    (14.6, h),
                    (13.35, h - 1.25),
                    (13.35, 1),
                    (14.2, 0),
                ]
            )
        )
    elif name.startswith("disc_"):
        mesh = disc(mesh, 1 if name == "disc_left" else -1)
    elif name.startswith("rod"):
        mesh = stave(mesh, color, int(name[3:]))
    elif name.startswith("marble"):
        mesh = marble(mesh, int(name[-1]) * 2 - 3)
    else:
        raise ValueError(name)
    scene.mesh(name, mesh, color=(1, 1, 1), roughness=0.38, **options)
    if name == "stand":
        stand(scene, name)
    elif name in ("jig", "rest"):
        pads = options["hulls"][16:]
        if pads:
            scene.visual(name, tr.util.concatenate(pads), color=(0.23, 0.13, 0.08), roughness=0.76)
    elif name.startswith("disc_"):
        scene.visual(name, tr.util.concatenate([inlay(74, 2.1), inlay(69.8, 0.75), inlay(18, 1.4)]), **WALNUT)
        scene.visual(name, inlay(15, 0.85), **BRASS)
