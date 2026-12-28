"""Convex cuts of timber, round-overs, grain and flush metal inlays."""

from functools import lru_cache

import numpy as np
import trimesh
from PIL import Image
from scipy.ndimage import gaussian_filter
from scipy.spatial import ConvexHull


def rim(profile):
    outline = np.asarray(profile, float)
    return outline[ConvexHull(outline).vertices]


def prism(profile, depth, y=0):
    points = np.array([(x, y + d, z) for x, z in profile for d in (-depth / 2, depth / 2)])
    return trimesh.convex.convex_hull(points)


def rect(x, y, z, w, d, h):
    return trimesh.creation.box([w, d, h]).apply_translation((x, y, z))


def circle(x, z, r, n=48):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.column_stack((x + r * np.cos(a), z + r * np.sin(a)))


def round_over(mesh, radius):
    # Inset each arris and sweep a spherical cutter back to the bearing planes.
    p = rim(mesh.vertices[:, [0, 2]])
    d = np.roll(p, -1, axis=0) - p
    d = d / np.linalg.norm(d, axis=1)[:, None]
    n = np.column_stack([d[:, 1], -d[:, 0]])
    m = np.roll(n, 1, axis=0)
    core = p - radius * (m + n) / (1 + (m * n).sum(1)[:, None])
    if np.any(((np.roll(core, -1, axis=0) - core) * d).sum(1) < 0):
        raise ValueError("Round-over exceeds the size of the part")
    t = np.linspace(0, 1, 2 if len(p) > 20 else 8)[None, :, None]
    around = m[:, None, :] * (1 - t) + n[:, None, :] * t
    around /= np.linalg.norm(around, axis=2)[:, :, None]
    ring = np.repeat(core, around.shape[1], axis=0)
    start, stop = mesh.bounds[:, 1]
    vertices = []
    normals = []
    for side, y in ((-1, start), (1, stop)):
        for a in np.linspace(0, np.pi / 2, 6):
            x, z = (around.reshape(-1, 2) * np.cos(a)).T
            normal = np.column_stack((x, np.full_like(x, side * np.sin(a)), z))
            centre = np.column_stack((ring[:, 0], np.full_like(x, y - side * radius), ring[:, 1]))
            vertices.extend(centre + radius * normal)
            normals.extend(normal)
    v = np.array(vertices)
    hull = ConvexHull(v)
    faces = hull.simplices.copy()
    a, b, c = v[faces].transpose(1, 0, 2)
    reverse = (np.cross(b - a, c - a) * hull.equations[:, :3]).sum(1) < 0
    faces[reverse] = faces[reverse, ::-1]
    indices, triangles = np.unique(faces, return_inverse=True)
    return trimesh.Trimesh(
        v[indices], triangles.reshape(-1, 3), vertex_normals=np.array(normals)[indices], process=False
    )


def rgb(color):
    return np.frombuffer(bytes.fromhex(color), dtype=np.uint8) / 255


@lru_cache(maxsize=1)
def grain():
    """Sawn stock with wandering latewood bands, fibre bundles and fine pores."""
    rng = np.random.default_rng(713)
    shape = (512, 768)

    def noise(y, x):
        a = gaussian_filter(rng.normal(size=shape), [y, x], mode="wrap")
        return a / a.std()

    y, x = np.indices(shape)
    radial = y + 4.5 * noise(42, 96) + 0.44 * noise(6, 18)
    bands = np.sin(0.38 * radial + 0.3 * np.sin(0.77 * radial))
    late = np.maximum(bands, 0) ** 5
    return 0.99 - 0.125 * late + 0.037 * noise(3, 53) + 0.037 * noise(0.35, 10) + 0.026 * noise(0.1, 1)


def texture(meshes, paints):
    """Pack each cut into its own strip and retain the closed mesh for inertia."""
    tiles = []
    uv = []
    for i, (mesh, paint) in enumerate(zip(meshes, paints, strict=True)):
        x, y, z = mesh.vertices.T
        coords = np.column_stack((x + 0.16 * y - 0.08 * z, z + 0.75 * y + 0.045 * x))
        coords -= coords.min(0)
        tile = np.roll(grain(), (83 * i, 142 * i), axis=(0, 1))
        tone = tile if paint not in {"b93826", "247fa6"} else 0.5 + 0.5 * tile
        tiles.append(np.clip(tone[:, :, None] * rgb(paint) * 255, 0, 255).astype(np.uint8))
        dims = coords.max(0)
        coords[:, 0] *= min(0.97 / dims[0], 0.008)
        coords[:, 1] *= min(0.97 / dims[1], 0.012)
        coords += 0.014
        coords[:, 1] = (i + coords[:, 1]) / len(paints)
        uv.append(coords)
    result = trimesh.util.concatenate(meshes)
    result.vertex_normals = np.vstack([m.vertex_normals for m in meshes])
    image = Image.fromarray(np.vstack(tiles))
    result.visual = trimesh.visual.TextureVisuals(uv=np.vstack(uv), image=image)
    return result.apply_scale(0.001)


def body(s, name, parts, xyz=(0, 0, 0), angle=0, mass=None, friction=0.54, *, roll=0, yaw=0):
    from scipy.spatial.transform import Rotation

    cuts = [round_over(m, r) for m, c, r in parts]
    paints = [c for m, c, r in parts]
    # The stationary plinth can use individual finishes.
    solid = texture(cuts, paints) if mass else texture(cuts[:1], paints[:1])
    s.mesh(
        name,
        solid,
        xyz=np.asarray(xyz) * 0.001,
        mass=mass or 1,
        fixed=mass is None,
        xyzw=Rotation.from_euler("ZYX", [yaw, angle, roll], degrees=True).as_quat(),
        color=(1, 1, 1),
        roughness=0.38 if mass else 0.45,
        hulls=[m.apply_scale(0.001) for m, c, r in parts],
        friction=friction,
    )
    if mass is None:
        for cut, paint in zip(cuts[1:], paints[1:]):
            s.visual(name, texture([cut], [paint]), roughness=0.44)


def inlay(s, name, meshes, color, metal=0.0):
    s.visual(
        name,
        flat_inlay(trimesh.util.concatenate(meshes)).apply_scale(0.001),
        color=rgb(color),
        roughness=0.25 if metal else 0.42,
        metallic=metal,
    )


def flat_inlay(mesh):
    # Keep the broad, sawn faces flat across the thin edges of the inlay.
    return trimesh.Trimesh(
        mesh.triangles.reshape(-1, 3),
        np.arange(len(mesh.faces) * 3).reshape(-1, 3),
        vertex_normals=np.repeat(mesh.face_normals, 3, axis=0),
        process=False,
    )
