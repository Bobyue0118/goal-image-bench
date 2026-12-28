"""Millimetre-scale woodworking and turned details, shared by the layouts."""

from functools import lru_cache

import numpy as np
import trimesh as tr
from PIL import Image
from scipy.ndimage import gaussian_filter

BRASS = dict(color=(0.91, 0.72, 0.45), metallic=0.85, roughness=0.29)
DARK = dict(color=(0.24, 0.125, 0.07), roughness=0.39)
PAIRS = (
    ((73, 66, 141), (200, 65, 103)),
    ((38, 105, 177), (221, 85, 47)),
    ((28, 149, 145), (241, 144, 47)),
    ((163, 183, 64), (89, 161, 150)),
    ((245, 176, 45), (63, 97, 156)),
    ((215, 66, 43), (137, 77, 142)),
)


def outline(z, a, b, radius):
    angle = np.linspace(0, np.pi / 2, 6) + np.arange(4)[:, None] * np.pi / 2
    offset = np.array([[1, 1], [-1, 1], [-1, -1], [1, -1]]) * [a - radius, b - radius]
    xy = offset[:, None] + radius * np.stack((np.cos(angle), np.sin(angle)), axis=2)
    return np.column_stack((xy.reshape(-1, 2), np.full(xy.size // 2, z)))


def loft(profile):
    rings = [outline(*p) for p in profile]
    n = len(rings[0])
    q = np.arange((len(rings) - 1) * n)
    j = q + 1 - n * ((q + 1) % n == 0)
    k = np.arange(1, n - 1)
    bottom = np.column_stack((k * 0, k + 1, k))
    faces = np.vstack(
        (np.column_stack((q, j, q + n)), np.column_stack((j, j + n, q + n)), bottom, bottom[:, ::-1] + len(q))
    )
    return tr.Trimesh(np.vstack(rings) * 0.001, faces, process=False)


def cheek(index):
    # Trace out from the roof of the blind mortise, along the sole and around the curved edge.
    profile = [(11, 7.5, 7.5, 0.36), (5, 7.5, 7.5, 0.36), (1.1, 11, 11, 0.55)]
    for z, a, r in [
        (1.1, 11.9, 1.3),
        (1.35, 12.35, 1.6),
        (1.85, 12.5, 1.9),
        (5, 12.5, 1.9),
        (9.5, 12.5, 1.9),
        (10.5, 12.75, 2.15),
        (11, 13.65, 2.35),
        (11.5, 14, 2.6),
        (14, 14, 2.6),
        (16.5, 14, 2.6),
        (19, 14, 2.6),
        (21, 14, 2.6),
        (21.5, 13.86, 2.45),
        (21.87, 13.5, 2.1),
        (22, 13, 1.6),
    ]:
        b = np.sqrt(72**2 - (22 * (index - 3) + z) ** 2)
        profile.append((z, a, b - max(0, min(z - 21.0, 0.99), 1.85 - z), r))
    return loft(profile)


def turned(profile, xyz, horizontal=False):
    part = tr.creation.revolve(np.asarray(profile) * 0.001, sections=48)
    if horizontal:
        part.apply_transform(tr.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))
    return part.apply_translation(np.asarray(xyz) * 0.001)


def sleeve(radius, width, x, y):
    a = width / 2
    r = radius
    return turned(
        [
            (r - 0.5, -a),
            (r - 0.15, -a),
            (r, -a + 0.12),
            (r, a - 0.12),
            (r - 0.15, a),
            (r - 0.5, a),
            (r - 0.5, -a),
        ],
        (x, y, 11),
        True,
    )


@lru_cache
def grain(seed):
    rng = np.random.default_rng(seed + 543)
    v, u = np.indices((512, 1024), dtype=np.float32)

    def noise(a, b):
        m = gaussian_filter(rng.standard_normal(v.shape, dtype=np.float32), (a, b))
        return m / m.std()

    # Wide growth bands, pores elongated with the grain and fine flecks in the finish.
    t = v + 9 * np.sin(u * 0.007 + seed) + 5 * noise(39, 96) + 1.2 * noise(12, 36)
    rings = np.cos(t * 0.52 + 0.0015 * v + np.sin(t * 0.11))
    return (
        1.02
        + 0.039 * noise(6, 68)
        + 0.029 * noise(0.54, 15)
        + 0.026 * noise(0.28, 1.25)
        - 0.097 * ((1 + rings) / 2) ** 5
        + 0.025 * np.cos(1.87 * t)
    )


def coat(mesh, uv, texture):
    mesh.visual = tr.visual.TextureVisuals(uv=uv, image=Image.fromarray(texture.clip(0, 255).astype("uint8")))
    return mesh


def frame_mesh(i, span, width):
    # One atlas and one closed physical mesh per rigid frame, including both rails for inertia.
    wood = grain(i)
    atlas = wood[:, :, None] * [235, 189, 132]
    v = np.minimum(np.arange(512), np.arange(511, -1, -1))
    parts, coords = [], []
    for k, d in enumerate((-1, 1)):
        block = cheek(i).apply_translation([d * span * 0.001, 0, 0])
        _, y, z = block.vertices.T * 1000
        x = block.vertices[:, 0] * 1000 - d * span
        coords.append(np.column_stack((0.5 + y / 169, 0.50 + (z - 11 + 0.67 * x + d * 12) / 158)))
        parts.append(block)
        rail = turned(
            [
                (0, -103),
                (5.8, -103),
                (5.9, -102.9),
                (5.9, -102),
                (5.9, 102),
                (5.9, 102.9),
                (5.8, 103),
                (0, 103),
            ],
            (0, d * width, 11),
            True,
        )
        x, y, z = rail.vertices.T * 1000
        coords.append(
            np.column_stack((0.5 + x / 223, 0.057 + k * 0.117 + (z - 11 + 0.45 * (y - d * width)) / 214))
        )
        parts.append(rail)
        band = (v >= 60 * k) & (v < 60 * (k + 1))
        atlas[band] = (0.42 * wood[band, :, None] + 0.58) * PAIRS[i][k]
    return coat(tr.util.concatenate(parts), np.vstack(coords), atlas)


def inlay(parts, layer, span, radius, width):
    # Two stepped faces per board. Only the assembled wheel shows the complete turned band.
    for lo, hi, depth in ((1.85, 9.5, 12.5), (11.5, 21, 14)):
        z = (3 - layer) * 22
        if hi < z - radius or lo > z + radius:
            continue
        ring = tr.creation.annulus((radius - width) * 0.001, radius * 0.001, height=0.00018, sections=128)
        ring.apply_transform(tr.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))
        ring.apply_translation([0, 0, z * 0.001])
        v, f = ring.vertices, ring.faces
        for level, sign in ((lo, 1), (hi, -1)):
            v, f, _ = tr.intersections.slice_faces_plane(v, f, [0, 0, sign], [0, 0, level * 0.001])
        ring = tr.Trimesh(v, f, process=False)
        for d in (-1, 1):
            parts.append(ring.copy().apply_translation([d * (span + depth) * 0.001, 0, 0]))


def hardware(scene, key, span, width, i, pins):
    brass = list(pins)
    dark = []
    inlay(dark, i, span, 36, 2.3)
    inlay(brass, i, span, 32, 1.25)
    inlay(dark, i, span, 12, 1.8)
    inlay(brass, i, span, 9, 4)
    for k, v in enumerate((-width, width)):
        caps = []
        for d in (-1, 1):
            dark.append(sleeve(6.35, 1.9, d * (span - 15), v))
            brass.extend([sleeve(6.13, 1.45, d * (span - 18.5), v), sleeve(6.08, 0.6, d * (span - 21), v)])
            # Through-tenon ends are exposed on the outer face of the wheel.
            x = d * (span + 12.58)
            brass.append(sleeve(5.1, 0.48, d * (span + 14.02), v))
            caps.append(turned([(0, -1.7), (4.65, -1.7), (4.65, 1.7), (0, 1.7)], (x, v, 11), True))
        scene.visual(key, tr.util.concatenate(caps), color=np.asarray(PAIRS[i][k]) / 255, roughness=0.34)
    scene.visual(key, tr.util.concatenate(brass), **BRASS)
    scene.visual(key, tr.util.concatenate(dark), **DARK)


def plinth(scene, hulls, y):
    base = loft(
        [
            (0, 141, 41, 7),
            (0.6, 142, 42, 8),
            (2, 143, 43, 9),
            (4, 143, 43, 9),
            (5, 144, 44, 10),
            (13, 144, 44, 10),
            (14.5, 143.6, 43.6, 9.6),
            (15.6, 142.6, 42.6, 8.6),
            (16, 141, 41, 7),
        ]
    )
    x, b, z = base.vertices.T * 1000
    base = coat(
        base,
        np.column_stack((0.5 + x / 310, 0.5 + (b + 0.85 * z) / 134)),
        grain(7)[:, :, None] * [133, 73, 43],
    )
    p = (0, y * 0.001, 0)
    scene.mesh("plinth", base, xyz=p, hulls=hulls, fixed=True, mass=0.27, color=(1, 1, 1), roughness=0.4)
    trim = [loft([(4.0, 143.8, 43.8, 9.8), (5.15, 144.06, 44.06, 10.06)]), *hulls[1:]]
    heads = []
    for x in (-135, 135):
        for b in (-35, 35):
            trim.append(turned([(0, 16), (3.6, 16), (3.45, 16.25), (2.9, 16.46), (0, 16.46)], (x, b, 0)))
            head = tr.creation.box((0.0048, 0.00065, 0.0001))
            head.apply_transform(tr.transformations.rotation_matrix(x * 0.03 + b, [0, 0, 1]))
            heads.append(head.apply_translation([0.001 * x, 0.001 * b, 0.01647]))
    scene.visual("plinth", tr.util.concatenate(trim), **BRASS)
    scene.visual("plinth", tr.util.concatenate(heads), **DARK)


def beech(i):
    mesh = tr.creation.icosphere(4, 0.027)
    x, y, z = mesh.vertices.T * 1000
    uv = np.column_stack((0.5 + x / 75, 0.5 + (z + 0.47 * y) / 65))
    return coat(mesh, uv, grain(9 + i)[:, :, None] * [234, 165, 93])
