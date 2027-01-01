"""Small workshop primitives. Draw in mm, convert once at the Scene boundary."""

from functools import cache
from pathlib import Path

import numpy as np
import trimesh as tm
from PIL import Image
from scipy.spatial.transform import Rotation

# Finish: sRGB paint, roughness and metallic fraction.
NAVY = ("#162d3c", 0.29, 0.34)
BLACK = ("#101922", 0.46, 0.08)
STEEL = ("#cbd1d6", 0.26, 0.85)
CHROME = ("#e4e2dc", 0.17, 0.94)
BRASS = ("#e3ae5a", 0.26, 0.80)
IVORY = ("#fff3d6", 0.36, 0.04)
RUBBER = ("#16232a", 0.78, 0.02)
PAINT = (("#ff3c25", 0.26, 0.13), ("#ffb20b", 0.27, 0.15), ("#0089f1", 0.26, 0.13))


def finish(spec):
    rgb, rough, metal = spec
    return dict(color=tuple(np.array(list(bytes.fromhex(rgb[1:]))) / 255), roughness=rough, metallic=metal)


def mm(values):
    return np.multiply(values, 0.001)


def place(mesh, xyz=(0, 0, 0), rotation=None):
    if rotation is not None:
        transform = np.eye(4)
        transform[:3, :3] = rotation.as_matrix()
        mesh.apply_transform(transform)
    return mesh.apply_translation(xyz)


def box(size, xyz, radius=0, bevel=0):
    """Pill-shaped or rectangular billet with a chamfer at each face."""
    if not radius:
        return place(tm.creation.box(extents=size), xyz)
    a, b, h = np.array(size) / 2
    corners = [
        (a - radius, b - radius),
        (radius - a, b - radius),
        (radius - a, radius - b),
        (a - radius, radius - b),
    ]
    arc = np.linspace(0, np.pi / 2, 10)
    theta = np.concatenate([arc + i * np.pi / 2 for i in range(4)])
    directions = np.column_stack((np.cos(theta), np.sin(theta)))
    offsets = np.repeat(corners, len(arc), axis=0)
    rings = [(radius, -h + bevel), (radius, h - bevel)]
    if bevel:
        rings = [(radius - bevel, -h), *rings, (radius - bevel, h)]
    points = np.vstack([np.c_[offsets + r * directions, np.full(len(theta), z)] for r, z in rings])
    return place(tm.convex.convex_hull(points), xyz)


def turned(profile, n=96):
    """Turn a counterclockwise radial cross section about local +Z."""
    return tm.creation.revolve(profile, sections=n)


def disc(r, z0, z1, edge=0, n=64):
    if not edge:
        return place(tm.creation.cylinder(r, z1 - z0, sections=n), (0, 0, (z0 + z1) / 2))
    return turned([(0, z0), (r - edge, z0), (r, z0 + edge), (r, z1 - edge), (r - edge, z1), (0, z1)], n)


def rim(inside, outside, z0, z1, edge=0.0, n=96):
    if not edge:
        return tm.creation.annulus(inside, outside, z1 - z0, sections=n).apply_translation(
            [0, 0, (z0 + z1) / 2]
        )
    a, b = inside, outside
    return turned(
        [(a, z0), (b, z0), (b, z1 - edge), (b - edge, z1), (a + edge, z1), (a, z1 - edge), (a, z0)], n
    )


def rim_hulls(inside, outside, low, high, count):
    """Convex wedges preserve the opening over a moving plunger or axle."""
    for a in np.arange(count) * 2 * np.pi / count:
        yield tm.Trimesh(
            vertices=[
                (r * np.cos(t), r * np.sin(t), z)
                for t in (a, a + 2 * np.pi / count)
                for r in (inside, outside)
                for z in (low, high)
            ],
            process=False,
        )


def spin(angle):
    return Rotation.from_euler("z", angle, degrees=True)


def stack(meshes):
    return tm.util.concatenate(tuple(meshes))


@cache
def artwork(name):
    with Image.open(Path(__file__).parent / "assets" / (name + ".jpg")) as image:
        return image.convert("RGB")


def smooth(mesh):
    return tm.graph.smooth_shade(mesh, angle=np.deg2rad(29), facet_minarea=None)


def print_on(scene, name, mesh, stock, size, roughness):
    mesh = smooth(mesh)
    uv = mesh.vertices[:, :2] / np.array(size) * (1, -1) + 0.5
    mesh.visual = tm.visual.TextureVisuals(uv=uv, image=artwork(stock))
    scene.visual(name, mesh.apply_scale(0.001), roughness=roughness)


def detail(scene, name, spec, *pieces):
    scene.visual(name, smooth(stack(pieces)).apply_scale(0.001), **finish(spec))


def solid(scene, name, mesh, spec, xyz, mass, hulls, *, rotation=None, fixed=True):
    # Preserve the mass properties of the closed, moving parts. Fixed trim
    # instead uses split edge normals so that flat faces shade independently.
    scene.mesh(
        name,
        (smooth(mesh) if fixed else mesh.copy()).apply_scale(0.001),
        xyz=mm(xyz),
        xyzw=(0, 0, 0, 1) if rotation is None else rotation,
        mass=mass,
        fixed=fixed,
        hulls=[piece.copy().apply_scale(0.001) for piece in hulls],
        **finish(spec),
    )
