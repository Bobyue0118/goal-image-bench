"""Small-scale painted timberwork. One drawing unit is 1.25 mm."""

from collections import defaultdict
from functools import cache
from pathlib import Path

import numpy as np
import trimesh as tm
from joinery import KEYS, SCALE, SOCKETS, timbers
from PIL import Image
from scipy.ndimage import gaussian_filter

# sRGB, roughness, metalness. A wood or stone finish uses a procedural diffuse map.
FINISH = {
    "cedar": ("ad5634", 0.56, 0),
    "vermilion": ("dc5c35", 0.4, 0),
    "lacquer": ("672e20", 0.38, 0),
    "shadow": ("231c1a", 0.82, 0),
    "teal": ("2d5556", 0.41, 0),
    "glaze": ("436a6c", 0.25, 0.06),
    "ridge": ("2e4344", 0.34, 0.04),
    "ochre": ("e9bb70", 0.45, 0.35),
    "brass": ("dcab5d", 0.28, 0.72),
    "ivory": ("f5deb2", 0.66, 0),
    "celadon": ("81aaa2", 0.48, 0),
    "stone": ("b6ab99", 0.78, 0),
    "light": ("d4c8b0", 0.71, 0),
    "slate": ("87817b", 0.81, 0),
}


@cache
def texture(finish):
    rng = np.random.default_rng(73)
    y, x = np.mgrid[:256, :512]

    def field(s):
        a = gaussian_filter(rng.standard_normal(x.shape), s, mode="wrap")
        return a / a.std()

    if finish in ("stone", "slate"):
        p = 0.052 * field(0.6) + 0.029 * field(3) + 0.033 * field(12)
    else:
        grain = y * 1.37 + 4 * np.sin(0.01227 * x + 0.055 * y) + 2 * field((7, 38))
        p = 0.06 * field((1, 26)) + 0.038 * field((4, 70)) + 0.02 * field(0.6) + 0.033 * np.cos(grain)
    base = np.array(list(bytes.fromhex(FINISH[finish][0])))
    return Image.fromarray(np.clip((1 + p[..., None]) * base, 0, 255).astype("uint8"))


def grid_faces(n, m):
    idx = np.arange(n * m).reshape(n, m)[:-1, :-1].ravel()
    return (idx[:, None, None] + [[0, m, m + 1], [0, m + 1, 1]]).reshape(-1, 3)


# Quads of a sharp-edged beam. Vertices split along the arrises.
CUBE = (
    np.array(
        [[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]],
        float,
    )
    * 0.5
)
BOX = CUBE[[[3, 2, 1, 0], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]].reshape(
    -1, 3
)
QUADS = (np.arange(6)[:, None, None] * 4 + [[0, 1, 2], [0, 2, 3]]).reshape(-1, 3)


class Craft:
    def __init__(self):
        self.batches = defaultdict(list)

        self.frame()

    def frame(self, side=0, origin=(0, 0, 0)):
        # Build one side in facade coordinates. The outside faces -Y.
        self.basis = np.linalg.matrix_power(np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1]]), side)
        self.origin = np.array(origin)

    def add(self, finish, points, faces, uv=None):
        v = points.reshape(-1, 3) @ self.basis + self.origin
        self.batches[finish].append((v, faces, uv))

    def box(self, finish, x, y, z, w, d, h):
        points = BOX * [w, d, h] + [x, y, z]
        self.add(finish, points, QUADS)

    def tube(self, finish, curve, radius, n=8):
        # Transport a circular profile along a line or a sampled tile roll.
        p = np.asarray(curve, float)
        t = np.gradient(p, axis=0)
        t /= np.linalg.norm(t, axis=1)[:, None]
        u = np.cross(t, np.eye(3)[np.max(abs(t), axis=0).argmin()])
        u /= np.linalg.norm(u, axis=1)[:, None]
        a = np.arange(n + 1) * 2 * np.pi / n
        v = p[:, None, :] + radius * (
            u[:, None, :] * np.cos(a)[None, :, None] + np.cross(t, u)[:, None, :] * np.sin(a)[None, :, None]
        )
        # Around x along gives outward normals.
        self.add(finish, v, grid_faces(len(p), n + 1)[:, ::-1])
        self.add(
            finish,
            v[[0, -1], :-1],
            np.vstack(
                [
                    np.c_[np.zeros(n - 2, int), np.arange(2, n), np.arange(1, n - 1)],
                    np.c_[np.zeros(n - 2, int), np.arange(1, n - 1), np.arange(2, n)] + n,
                ]
            ),
        )

    def column(self, x, y, base, top, radius):
        for a, b, r, col in [
            (base, top, radius, "vermilion"),
            (base, base + 1.4, 1.25 * radius, "slate"),
            (base + 1.4, base + 1.95, radius * 1.15, "ochre"),
            (top - 1.1, top, 1.16 * radius, "ochre"),
        ]:
            self.tube(col, [(x, y, a), (x, y, b)], r, 14)

    def tablet(self, name, y, z, w, h):
        self.box("ochre", 0, y + 0.55, z, w + 1, 1, h + 1)
        self.add(
            name,
            np.array(
                [[-w / 2, y, z - h / 2], [w / 2, y, z - h / 2], [w / 2, y, z + h / 2], [-w / 2, y, z + h / 2]]
            ),
            np.array([[0, 1, 2], [0, 2, 3]]),
            np.array([[0, 1], [1, 1], [1, 0], [0, 0]], float),
        )

    def surfaces(self):
        for material, group in self.batches.items():
            verts, faces, uvs = zip(*group)
            offset = np.cumsum([0] + [len(v) for v in verts[:-1]])
            v = np.vstack(verts)
            mesh = tm.Trimesh(
                v * (0.001 * SCALE), np.vstack([f + i for i, f in zip(offset, faces)]), process=False
            )
            color, rough, metal = FINISH.get(material, ("ffffff", 0.45, 0.1))
            if uvs[0] is not None:
                im = Image.open(Path(__file__).parent / "assets" / f"{material}.png").convert("RGB")
                mesh.visual = tm.visual.TextureVisuals(uv=np.vstack(uvs), image=im)
            elif material in ("vermilion", "cedar", "stone", "slate"):
                uv = np.column_stack([v[:, 0] + 0.8 * v[:, 1] + 0.14 * v[:, 2], v[:, 2] + 0.07 * v[:, 1]])
                if material in ("stone", "slate"):
                    uv = np.column_stack([v[:, 0] + 0.23 * v[:, 2], v[:, 1] + 0.63 * v[:, 2]])
                if material == "vermilion":
                    uv = np.column_stack([v[:, 2], v[:, 0] + 0.6 * v[:, 1]])
                mesh.visual = tm.visual.TextureVisuals(uv=uv / [54, 27], image=texture(material))
                color = "ffffff"
            yield dict(
                mesh=mesh, color=np.array(list(bytes.fromhex(color))) / 255, roughness=rough, metallic=metal
            )

    def rail(self, length, depth, base, height, n, masonry=False, centre=0):
        """Handrail with through posts, lower runner and pierced infill."""
        mat = "light" if masonry else "vermilion"
        sub = "stone" if masonry else "cedar"
        w = 2.5 if masonry else 1.55
        y = -depth
        for z, size in [(height - 0.55, 1.05), (1.15, 1.3)]:
            self.box(mat, centre, y, base + z, length, w, size)
        step = length / n
        for j in range(n + 1):
            x = centre - length / 2 + j * step
            self.box(sub, x, y, base + height * 0.5, w, w, height)
            self.box(mat, x, y, base + height + 0.5, w * 1.15, w * 1.15, 0.95)
            if j < n:
                for t in (0.33, 0.67):
                    self.box(mat, x + step * t, y, base + height * 0.5, 0.55 * w, 0.5 * w, height - 1)
                if not masonry:
                    self.box(mat, x + 0.5 * step, y, base + height * 0.53, step * 0.4, 0.5 * w, 0.56)

    def stones(self):
        for side in range(4):
            self.frame(side)
            length, d = (220, 78) if side % 2 == 0 else (155, 110)
            self.box("stone", 0, -d, 1.5, length, 2, 3.0)
            for i in range(3):
                n = round(length / 19) + i % 2
                for j in range(n):
                    x = length * ((j + 0.5) / n - 0.5)
                    self.box("slate", x, -d, 5 + i * 5, length / n - 0.24, 1.8, 4.8)
            self.box("light", 0, -d, 18.6, length + 1, 2.6, 1.95)
            if side in (0, 2):
                for s in (-1, 1):
                    self.rail(68, 67, 21, 6, 6, True, s * 62)
                    self.box("light", s * 62, -67, 21.6, 68, 9, 1.2)
                if side == 2:
                    self.rail(56, 67, 21, 6, 5, True)
            else:
                self.rail(131, 96, 21, 6, 10, True)
                self.box("light", 0, -96, 21.6, 131, 6, 1.2)
            if side in (0, 2):
                self.box("cedar", 0, -25, 24, 88, 6, 6)
                self.box("ochre", 0, -25, 27.03, 82, 0.7, 0.1)
        self.frame()
        self.box("stone", 0, 0, 20.1, 222, 158, 1.6)
        for i in range(-5, 6):
            for j in range(-4, 5):
                self.box("stone", 20 * i, 17.5 * j, 20.94, 19.9, 17.39, 0.12)
        self.box("stone", 0, -79.32, 20, 55, 0.8, 2)
        for i in range(7):
            for side in (-1, 1):
                self.box("stone", side * 26, -82 - i * 5, 12 - i * 1.5, 3, 5, 24 - i * 3)
            self.box("stone", 0, -82 - i * 5, 10.5 - i * 1.5, 49, 5, 21 - i * 3)
            self.box("light", 0, -84.3 - i * 5, 20.65 - i * 3, 49, 0.62, 0.7)

    def bracket(self, x, y, z, size=1):
        # Alternating cantilever blocks pick up the purlin under the eave.
        def beam(a, b, t, w, d, h, col):
            self.box(col, x + a * size, y + b * size, z + t * size, w * size, d * size, h * size)

        beam(0, 0, 0, 3.6, 3.6, 1.6, "ochre")
        beam(0, -0.1, 1.35, 7.2, 2.6, 1.35, "vermilion")
        for s in (-1, 1):
            beam(2.65 * s, -0.65, 2.5, 1.7, 3.5, 1.2, "cedar")
            beam(2.65 * s, -1.3, 3.7, 3.8, 2, 1.3, "vermilion")
        beam(0, -1.3, 2.55, 2.3, 4.6, 1.2, "teal")
        beam(0, -2.6, 3.7, 2.1, 2, 1.6, "ochre")

    def facade(self, length, depth, bottom, top, bays, sign=None, doors=False):
        """Set the lattice behind an open colonnade and a painted bracket course."""
        y = -depth
        post = y + 2.5
        wall = y + 5.85
        lintel = top - 7
        height = lintel - bottom
        step = length / bays
        self.box("cedar", 0, y + 3.8, bottom + 1.2, length + 3, 7.2, 2.35)
        self.box("shadow", 0, wall + 0.65, bottom + height * 0.5, length + 1, 1.8, height)
        for i in range(bays):
            x = -length * 0.5 + (i + 0.5) * step
            if doors and i == bays // 2:
                for side in (-1, 1):
                    self.box(
                        "lacquer",
                        x + side * 0.37 * step,
                        wall - 0.3,
                        bottom + height * 0.5,
                        0.24 * step,
                        1.4,
                        height,
                    )
                    self.box(
                        "brass", x + side * 0.29 * step, wall - 1.2, bottom + height * 0.42, 0.7, 0.55, 1
                    )
                continue
            self.box("cedar", x, wall, bottom + 0.19 * height, step - 0.45, 0.9, 0.38 * height)
            self.box("ivory", x, wall - 0.28, bottom + 0.65 * height, step - 1.2, 0.14, 0.59 * height)
            self.box("vermilion", x, wall - 0.46, bottom + 0.19 * height, step - 2, 0.2, 0.26 * height)
            for j in range(6):
                self.box(
                    "cedar",
                    x + step * ((j + 0.5) / 6 - 0.5),
                    wall - 0.42,
                    bottom + 0.68 * height,
                    0.61,
                    0.72,
                    0.64 * height,
                )
            for t in (0.37, 0.51, 0.84, 0.98):
                self.box("cedar", x, wall - 0.49, bottom + t * height, step, 0.83, 0.63)
            self.box("ochre", x, wall - 0.83, bottom + 0.37 * height, step - 0.4, 0.26, 0.29)
        for i in range(bays + 1):
            x = -length * 0.5 + i * step
            self.column(x, post, bottom + 1, lintel, 1.52 if height > 15 else 1.17)
            self.bracket(x, post + 0.6, lintel + 1.4, 0.82)
        self.box("ivory", 0, y + 2.9, lintel, length + 3, 4.9, 1.65)
        self.box("celadon", 0, y + 0.39, lintel, length + 2, 0.2, 1.21)
        self.box("lacquer", 0, y + 4.1, top - 3.4, length + 3, 3.6, 6.7)
        self.box("vermilion", 0, y + 1.8, top - 1.2, length + 3.6, 3.6, 2.4)
        self.box("ochre", 0, y - 0.05, top - 2.1, length + 3.6, 0.1, 0.42)
        self.box("brass", 0, y - 0.02, lintel - 0.8, length + 3.1, 0.13, 0.28)
        for x in np.linspace(-length * 0.5, length * 0.5, 2 * bays + 1):
            self.box("ochre", x, y + 0.23, lintel, 1.3, 0.25, 0.91)
        if sign is not None:
            width = 27 if sign == "attic" else 32
            self.tablet(sign, y - 0.11, top - 6.55, width, 8.7)
        if doors and length > 65:
            for side in (-1, 1):
                x = side * length * 0.29
                z = lintel - 3.5
                self.tube("brass", [(x, y + 2.4, z - 4.1), (x, y + 2.4, lintel)], 0.52)
                self.tube("vermilion", [(x, y + 2.4, z - 1.9), (x, y + 2.4, z + 1.9)], 1.85, 12)
                for dz in (-2, 2):
                    self.tube("ochre", [(x, y + 2.4, z + dz - 0.34), (x, y + 2.4, z + dz + 0.34)], 1.49, 12)

    def gate(self, name):
        self.frame(0 if name == "portico" else 2)
        for side in (-1, 1):
            x = side * 57.5
            # The cheeks of the open mortise share the width and height
            # of the contact solids. Leave the gap visible on both faces.
            self.box("cedar", x, 0, 5.5, 27, 24, 11)
            self.box("vermilion", side * 50, 0, 28.5, 12, 24, 7)
            self.box("cedar", side * 43.25, 0, 16, 1.5, 24, 32)
            for j in range(3):
                self.box("vermilion", x + (j - 1) * 8, -12.06, 4.5, 7.5, 0.25, 6.4)
                self.box("ochre", x + (j - 1) * 8, -12.22, 4.5, 0.44, 0.12, 4.2)
            self.box("teal", x, -12.06, 9.4, 27, 0.3, 1.8)
            self.box("ochre", x, -12.25, 9.4, 27, 0.1, 0.37)
            self.box("teal", side * 50, -12.06, 28.4, 12, 0.3, 3.1)
            self.box("ochre", side * 50, -12.25, 28.4, 12, 0.1, 0.67)
            self.box("brass", side * 55, 0, 32, 1.4, 23.9, 0.1)
        self.facade(81, 12, 0, 32, 5, name, name == "portico")
        self.box("lacquer", 0, 10.9, 16, 85, 2, 31.9)
        for x in np.arange(-40, 41, 10):
            self.box("cedar", x, 11.8, 16, 0.9, 0.4, 31.9)

    def wing(self, name):
        self.frame(1 if name == "east" else 3)
        self.facade(48, 9, 0, 32, 3, doors=name == "west")
        self.box("cedar", 0, 8, 16, 53, 2, 31.9)
        self.box("cedar", 0, 0, 34, 52, 16, 4)
        self.box("teal", 0, -8.04, 34, 52, 0.12, 2.1)
        self.box("ochre", 0, -8.15, 34, 52, 0.1, 0.37)
        for s in (-1, 1):
            x = s * 41.5
            # A projecting horizontal tenon carries a narrow raised shoulder.
            self.box("cedar", x, 0, 17, 29, 23, 6)
            self.box("ochre", x, 8, 20, 28, 1, 0.1)
            self.box("ochre", s * 56.05, 0, 17, 0.12, 23, 0.54)
            self.box("lacquer", x, -3.5, 25, 28.9, 4, 10)
            self.box("vermilion", x, -6.5, 30, 29, 10, 4)
            self.box("celadon", x, -11.55, 29, 29, 0.12, 0.97)
            self.box("teal" if name == "east" else "lacquer", x, -6.5, 32, 26, 9.5, 0.08)
            for j in range(1 if name == "west" else 2):
                centre = x + (j - 0.5) * 8 if name == "east" else x
                for a, b in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
                    self.tube(
                        "ochre", [(centre + 3.5 * a, -6.5, 32.1), (centre, 3.5 * b - 6.5, 32.1)], 0.38, 6
                    )
            for j in range(3):
                self.box("vermilion", s * 55.93, -3.5 - j * 3, 24, 0.16, 1.6, 8)
            for j in range(2):
                colx = s * (33 + j * 16)
                self.column(colx, -8, 20, 28, 1.68)
                self.bracket(colx, -8, 26.1, 0.6)
        if name == "east":
            t = np.linspace(0, 2 * np.pi, 25)
            self.tube("ochre", np.c_[5.5 * np.cos(t), np.full_like(t, -3.9), 13 + 5.5 * np.sin(t)], 0.47)

    def eaves(self, w, d, top_w, top_d, height):
        """Each slope is ruled between a lifted drip line and a smaller upper rectangle."""
        for side in range(4):
            self.frame(side)
            a, b, u, v = np.array((w, d, top_w, top_d) if side % 2 == 0 else (d, w, top_d, top_w)) * 0.5

            def slope(f, t):
                # f spans a side, t is the distance up the roof.
                f, t = np.broadcast_arrays(f, t)
                z = 3.0 + (height - 3.0) * (0.21 * t + 0.79 * t * t)
                z += 8 * (f**8) * (1 - t) ** 2
                return np.stack([(a + (u - a) * t) * f, -b + (b - v) * t, z], axis=-1)

            edge = np.linspace(-1, 1, 41)[:, None]
            depth = np.linspace(0, 1, 9)
            p = slope(edge, depth[None, :])
            faces = grid_faces(len(edge), len(depth))
            self.add("teal", p, faces)
            self.add("cedar", p - [0, 0, 2.2], faces[:, ::-1])
            strip = np.stack([p[:, 0] - [0, 0, 2.2], p[:, 0]], axis=1)
            self.add("vermilion", strip, grid_faces(len(edge), 2))
            self.tube("ridge", p[:, 0], 0.73)
            self.tube("ochre", p[:, 0] - [0, 0, 1.33], 0.24, 6)
            for i, q in enumerate(np.linspace(-a + 0.84, a - 0.84, int(a * 0.92))):
                # Tile rolls terminate at the diagonal hip, not at a rectangular crop.
                run = min(1, (a - abs(q)) / (a - u))
                t = np.linspace(0, run, 7)
                curve = slope(q / (a + (u - a) * t), t)
                curve[:, 2] += 0.18
                self.tube("glaze" if i % 4 else "teal", curve, 0.49, 7)
                e = curve[0]
                self.tube("glaze", [e - [0, 0.86, 0], e + [0, 0.1, 0]], 0.69, 8)
                self.tube("ivory", [e - [0, 0.41, 2], e + [0, 0.56, 2]], 0.38, 6)
            hip = p[-1] + [0, 0, 1.1]
            self.tube("ridge", hip, 1.27)
            self.tube("glaze", hip + [0, 0, 0.98], 0.63)
            # The small ceramic finial marks the tip of each hip.
            q = hip[0]
            self.tube("ridge", [q + [1, -1, 2.9], q + [0.95, -0.95, 0.91], q], 1.06)
            self.tube("ochre", [q + [1, -1, 2.9], q + [1, -1, 3.35]], 0.65)

    def storey(self, name, dim):
        w, d, a, b, f, h, k, key_depth, u, v = dim
        dw, dd = (a + 22, b + 23) if name != "attic" else (a + 7, b + 7)
        self.eaves(w, d, dw, dd, f - 1)
        self.frame()
        self.box("cedar", 0, 0, f - 1, dw + 1, dd + 1, 2)
        self.box("vermilion", 0, 0, f - 0.48, dw + 2, dd + 2, 0.71)
        self.box("ochre", 0, 0, f - 0.93, dw + 2, dd + 2, 0.21)
        for side in range(4):
            self.frame(side)
            length, depth = (a - 5, b * 0.5) if side % 2 == 0 else (b - 6, a * 0.5)
            n = 5 if side % 2 == 0 else 3
            if name == "attic":
                n = 3 if side % 2 == 0 else 2
            self.facade(
                length, depth, f, h, n, name if side == 0 else None, doors=side == 0 and name != "attic"
            )
            if name != "attic":
                self.rail(
                    dw - 3 if side % 2 == 0 else dd - 3,
                    (dd if side % 2 == 0 else dw) * 0.5 - 1.5,
                    f,
                    5.7,
                    10 if side % 2 == 0 else 7,
                )
        self.frame()
        # Cedar-lined socket. The metal pins mark the projecting cheeks.
        depth = 12 if name in SOCKETS else 8
        for s in (-1, 1):
            self.box("cedar", 0, s * (v / 2 + 1), h - depth / 2, a - 6, 2, depth)
            self.box("cedar", s * (u / 2 + 1), 0, h - depth / 2, 2, v, depth)
        self.box("lacquer", 0, 0, h - depth - 0.5, u + 1, v + 1, 1)
        for finish, x, y, bottom, top, width, length in timbers(name, h, u, v):
            coat = 0.12 if bottom < 0 else 0
            self.box(finish, x, y, (bottom + top) / 2, width + coat, length + coat, top - bottom + coat)
            if finish == "vermilion":
                self.box("ochre", x, y, top, width - 1, 0.36, 0.1)
                for s in (-1, 1):
                    q = x + s * (width / 2 - 2)
                    self.tube("brass", [(q, y, top), (q, y, top + 0.18)], 0.79)
        if name in KEYS:
            # Timber soffit and visible T-shaped foot.
            self.box("cedar", 0, 0, (f - 1) / 2, dw + 5, dd + 5, f - 0.8)
            _, length, width, _ = KEYS[name]
            for s in (-1, 1):
                self.box("lacquer", s * (dw / 2 - 1), 0, -0.10, 2, dd + 5, 0.16)
                self.box("lacquer", 0, s * (dd / 2 - 1), -0.10, dw + 5, 2, 0.20)
                self.box("ochre", 0, s * (width / 2 - 1), -10.08, length - 2, 0.4, 0.05)
                # Painted geometric medallions on the two ceiling panels.
                xx = s * (dw + length) / 4
                for radius, col in ((7.5, "lacquer"), (6.6, "ochre"), (3.3, "ochre")):
                    theta = np.linspace(0, 2 * np.pi, 9)
                    self.tube(
                        col, np.c_[xx + radius * np.cos(theta), radius * np.sin(theta), theta * 0 - 0.1], 0.2
                    )
        if name == "gallery":
            # Sloping pediment over the entrance porch.
            for s in (-1, 1):
                q = np.linspace(0, 1, 13)
                z = 18 - 14 * q + 3 * q**2
                edge = np.c_[s * q * 24, np.full_like(q, -70), z]
                for off, col, r in [(0, "ridge", 1.24), (-1.9, "vermilion", 1.18), (-3.1, "ochre", 0.29)]:
                    self.tube(col, edge + [0, 0, off], r)
                gable = np.stack([edge - [0, 0, 1], edge + [0, 15, 0]], axis=1)
                self.add("teal", gable, grid_faces(len(q), 2)[:, ::s])
                for j in range(7):
                    self.tube("glaze", edge + [0, j * 2 + 0.5, 0], 0.44)
                self.add(
                    "cedar",
                    np.array([[0, -69, 4], [s * 24, -69, 4], [0, -69, 17]]),
                    np.array([[0, 1, 2]])[:, ::s],
                )

            t = np.linspace(0, 2 * np.pi, 43)
            radius = 2 + 0.51 * np.sin(t * 6)
            self.tube(
                "ivory", np.c_[radius * np.cos(t), np.full_like(t, -69.45), 9 + radius * np.sin(t)], 0.34
            )
            self.tube("brass", [(0, -69.5, 9), (0, -69.15, 9)], 1.08)
            for s in (-1, 1):
                self.tube(
                    "celadon",
                    [
                        (s * 3.5, -69.3, 6),
                        (s * 4, -69.3, 8),
                        (s * 6, -69.3, 8.1),
                        (s * 6.4, -69.3, 6.4),
                        (s * 11, -69.3, 6.4),
                    ],
                    0.42,
                )

    def crown(self):
        self.eaves(105, 69, 60, 14, 10)
        self.frame()
        self.box("ridge", 0, 0, 11, 62, 14, 3.2)
        for s in (-1, 1):
            self.box("celadon", 0, 6.95 * s, 12.1, 61, 0.2, 0.75)
            self.box("ochre", 0, 6.95 * s, 18.6, 60, 0.2, 0.47)
        self.box("glaze", 0, 0, 15.5, 60, 13.9, 7.5)
        for z, col in [(13, "ridge"), (14, "teal"), (19, "ridge")]:
            self.box(col, 0, 0, z, 61.5, 14, 0.66)
        for x in np.arange(-27, 28, 3):
            self.box("teal", x, 0, 16.7, 0.51, 14, 4.3)
        for s in (-1, 1):
            for x in np.arange(-25.5, 28, 6):
                self.tube("ochre", [(x, s * 6.9, 16.2), (x, s * 7.09, 16.2)], 0.62, 8)
        self.box("ridge", 0, 0, 20, 63, 13.3, 1.85)
        self.tube("glaze", [(-31, 0, 21), (31, 0, 21)], 2.24, 12)
        for s in (-1, 1):
            crest = np.array([[25, 0, 21], [29, 0, 22.2], [32, 0, 25], [32.8, 0, 28], [31.2, 0, 29]]) * [
                s,
                1,
                1,
            ]
            self.tube("ridge", crest, 1.95, 10)
            self.tube("brass", crest + [0, 0, 1.36], 0.69, 8)
            for t in (-1, 1):
                self.tube("brass", [(s * 32, t * 1.7, 25), (s * 32, t * 2.2, 25)], 0.75)
            for j in range(4):
                self.tube("ochre", [(s * (24 - j * 2.5), 0, 22), (s * (24.7 - j * 2.5), 0, 23.2)], 0.52)
