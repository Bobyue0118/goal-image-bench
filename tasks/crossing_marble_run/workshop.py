"""Milled stock, swept rails, inlays and brass fittings. Local units are mm."""

from functools import cache

import numpy as np
import trimesh as tm
from PIL import Image
from scipy.ndimage import gaussian_filter
from scipy.spatial import HalfspaceIntersection
from scipy.spatial.transform import Rotation

MAPLE, CHERRY, JADE, ORANGE = range(4)
BANK = 0.135
COLORS = [(239, 195, 137), (187, 113, 65), (29, 114, 101), (216, 74, 25)]


def hull(pts):
    return tm.convex.convex_hull(np.asarray(pts, float))


def box(size, pos):
    return tm.creation.box(extents=size).apply_translation(pos)


@cache
def veneer():
    """Four bands at 4 pixels/mm, with longitudinal fibres, rays and pores."""
    rng = np.random.default_rng(4086)
    y, x = np.indices((704, 1024), dtype="f")
    panels = []
    for col in COLORS:

        def noise(r, c):
            a = gaussian_filter(rng.standard_normal(x.shape, dtype="f"), (r, c))
            return a / a.std()

        t = y + 4.3 * np.sin(0.005 * x + 0.019 * y) + 0.4 * noise(5, 22) + 1.6 * noise(27, 65)
        rings = np.sin(0.51 * t + 2.3 * np.sin(0.063 * t) + 0.0016 * x)
        pores = np.maximum(0, noise(0.42, 4.1) - 0.84) ** 2
        shade = 0.035 * noise(6, 48) + 0.026 * noise(0.67, 10) + 0.022 * noise(0.5, 1.2)
        shade += 0.022 * rings - 0.077 * np.maximum(0, rings) ** 8 - 0.048 * pores
        rgb = np.asarray(col) * (1 + shade[..., None] * [0.78, 1.0, 1.17])
        panels.append(np.clip(rgb, 0, 255).astype("uint8"))
    return Image.fromarray(np.concatenate(panels))


@cache
def cutter():
    return tm.creation.icosphere(subdivisions=2).vertices


def eased(solid, r):
    n = solid.face_normals
    planes = np.c_[n, r - (n * solid.triangles[:, 0]).sum(1)]
    corners = HalfspaceIntersection(planes, solid.center_mass).intersections
    return hull((corners[:, None, :] + r * cutter()).reshape(-1, 3))


def loft(path, profile):
    """Connect successive milled cross sections without faceting their long faces."""
    verts = [path(t, y, z) for t in np.linspace(0, 1, 81) for y, z in profile]
    n = len(profile)
    end = len(verts) - n
    faces = []
    for i in range(0, end, n):
        for j in range(n):
            a, b = i + j, i + (j + 1) % n
            faces.extend([(a, b, b + n), (a, b + n, a + n)])
    for j in range(1, n - 1):
        faces.extend([(0, j + 1, j), (end, end + j, end + j + 1)])
    m = tm.Trimesh(verts, faces, process=False)
    if m.volume < 0:
        m.invert()
    return m


class Piece:
    def __init__(self):
        self.wood = []
        self.collision = []
        self.heads = []
        self.slots = []
        self.inlay = []

    def block(self, size, centre, colour, r=1.6, grain=None):
        m = box(size, centre)
        self.collision.append(m)
        self.wood.append((eased(m, r), colour, np.argmax(size) if grain is None else grain))

    def screw(self, x, y, z, r=3.1, up=False):
        # Slotted, flush brass screws. Their top faces stand 0.2 mm proud.
        head = tm.creation.cylinder(radius=r, height=0.42, sections=48)
        slot = box((1.45 * r, 0.45, 0.12), (0, 0, 0.23))
        slot.apply_transform(tm.transformations.rotation_matrix(x * 0.1 + y * 0.08 + z * 0.2, [0, 0, 1]))
        for part, store in [(head, self.heads), (slot, self.slots)]:
            if not up:
                part.apply_transform(tm.transformations.rotation_matrix(-np.sign(y) * np.pi / 2, [1, 0, 0]))
            store.append(part.apply_translation([x, y, z]))

    def channel(self, path, h1, h2, z, lip=23, curved=False):
        """Shallow V bed with two tall cheeks. The mitres have small rolling clearances."""
        for s in (-1, 1):
            cuts = np.linspace(0, 1, 17 if curved else 2)
            for a, b in zip(cuts, cuts[1:]):
                bed = [
                    path(t, s * y, h)
                    for t in (a, b)
                    for y in (0, 22)
                    for h in (z, h1 + (h2 - h1) * t + BANK * y)
                ]
                rim = [
                    path(t, s * y, h) for t in (a, b) for y in (22, 28) for h in (z, h1 + (h2 - h1) * t + lip)
                ]
                self.collision.extend([hull(bed), hull(rim)])

            def bank(t, y, f):
                top = h1 + (h2 - h1) * t + BANK * y
                return path(t, s * y, top if f else z)

            def cheek(t, y, h):
                top = h1 + (h2 - h1) * t + lip
                return path(t, s * y, top + h if h <= 0 else z + h - 1)

            prof = [(22, 1)]
            for centre, a in [(26.7, -np.pi / 2), (26.7, 0), (23.3, np.pi / 2)]:
                for t in np.linspace(a, a + np.pi / 2, 7):
                    if a < 0:
                        prof.append((centre + 1.3 * np.cos(t), 2.3 + 1.3 * np.sin(t)))
                    else:
                        prof.append((centre + 1.3 * np.cos(t), -1.3 + 1.3 * np.sin(t)))
            # Two thin maple inlays run level with the ball's equator.
            for h, width in [(14.0, 1.25), (17.0, 0.55)]:
                low = h - lip
                profile = [(27.93, low), (28.09, low), (28.09, low + width), (27.93, low + width)]
                self.inlay.append(loft(cheek, profile))
            rim = loft(cheek, prof)
            bed = loft(bank, [(0, 0), (22, 0), (22, 1), (0, 1)])
            # Split the top normals from the bank's sides and end caps.
            v = bed.vertices.reshape(-1, 4, 3)
            tang = np.gradient(v, axis=0)
            nt = np.cross(tang, v[:, 2:3] - v[:, 3:4]) * s
            nt /= np.linalg.norm(nt, axis=2, keepdims=True)
            nt[:, :2] = [0, 0, -1]
            bed.vertex_normals = nt.reshape(-1, 3)
            self.wood.extend([(bed, MAPLE, 3 if curved else 0), (rim, CHERRY, 3 if curved else 0)])

    def add(self, scene, name, pos, mass, fixed=False):
        uvs = []
        for i, (m, stain, axis) in enumerate(self.wood):
            if axis == 3:
                x, y, z = m.vertices.T
                u = 75 * np.arctan2(x, y + 75)
                v = np.hypot(x, y + 75) - 75 + 0.88 * (z - z.mean())
            else:
                p, q, r = np.roll((m.vertices - m.bounds.mean(0)).T, -axis, axis=0)
                u = p + 0.06 * r
                v = q + 0.85 * r
            uvs.append(
                np.column_stack(
                    (0.5 + (u + 14 * np.cos(i)) / 256, (stain + 0.5 + (v + 7 * np.sin(2 * i)) / 176) / 4)
                )
            )
        mesh = tm.util.concatenate([m for m, _, _ in self.wood]).apply_scale(0.001)
        mesh.vertex_normals = np.vstack([m.vertex_normals for m, _, _ in self.wood])
        mesh.visual = tm.visual.TextureVisuals(uv=np.concatenate(uvs), image=veneer())
        scene.mesh(
            name,
            mesh,
            xyz=np.asarray(pos[:3]) * 0.001,
            xyzw=Rotation.from_euler("zy", [pos[3], pos[4] if len(pos) > 4 else 0], degrees=True).as_quat(),
            mass=mass,
            friction=0.62,
            fixed=fixed,
            hulls=[m.apply_scale(0.001) for m in self.collision],
            color=(1, 1, 1),
            roughness=0.42,
        )
        for group, colour, metal in [
            (self.inlay, (0.82, 0.51, 0.22), 0.06),
            (self.heads, (0.96, 0.69, 0.31), 0.82),
            (self.slots, (0.13, 0.059, 0.024), 0.39),
        ]:
            if group:
                m = tm.util.concatenate(group).apply_scale(0.001)
                scene.visual(
                    name,
                    tm.graph.smooth_shade(m, angle=0.66, facet_minarea=None),
                    color=colour,
                    roughness=0.31,
                    metallic=metal,
                )
