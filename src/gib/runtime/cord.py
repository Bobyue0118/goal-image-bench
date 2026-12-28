"""Newton 1D flexes. Each named layout entry contains the actual node coordinates in metres."""

import numpy as np
import warp as wp
from scipy.spatial.transform import Rotation


def split(scene, layout):
    return {
        key: value
        for key, value in layout.items()
        if key not in scene.get("cord", {}) and key not in scene.get("cloth", {})
    }


def check_cords(scene, poses):
    """Layouts contain the same finite centreline samples in material order."""
    for kind in ("cloth", "cord"):
        for name, row in scene.get(kind, {}).items():
            if not row.get("attached"):
                continue
            occupied = set(
                np.flatnonzero(np.asarray(row["masses"]) == 0.0) if kind == "cloth" else row.get("pinned", ())
            )
            for joint in row.get("attached", ()):
                i, body = joint["node"], joint["body"]
                if (
                    type(i) is not int
                    or i in occupied
                    or not 0 <= i < len(scene["start"][name])
                    or body not in split(scene, poses)
                ):
                    raise ValueError(f"Invalid rigid attachment on {name}")
                occupied.add(i)

                # MuJoCo computes the local body anchor at compile time from the opening.
                def local(layout):
                    pose = layout[body]
                    return Rotation.from_quat(pose[3:]).inv().apply(np.asarray(layout[name][i]) - pose[:3])

                if np.linalg.norm(local(scene["start"]) - local(poses)) > 0.0005:
                    raise ValueError(f"Moved the attachment of {name} on {body}")
    for name, row in scene.get("cord", {}).items():
        if (
            not name.isidentifier()
            or name in scene["bodies"]
            or name not in scene["start"]
            or name not in poses
        ):
            raise ValueError(f"Invalid cord name or missing layout for {name}")
        a = np.asarray(scene["start"][name], dtype=float)
        b = np.asarray(poses[name], dtype=float)
        if (
            a.ndim != 2
            or a.shape[1] != 3
            or len(a) < 3
            or b.shape != a.shape
            or not np.isfinite(a).all()
            or not np.isfinite(b).all()
        ):
            raise ValueError(f"Invalid cord nodes for {name}")
        if (
            not np.isfinite([row["radius"], row["node_mass"], row["mu"]]).all()
            or row["radius"] <= 0
            or row["node_mass"] <= 0
            or row["mu"] < 0
        ):
            raise ValueError(f"Invalid cord material for {name}")
        colors = np.asarray([row["color_srgb"], row["tracer_srgb"]], dtype=float)
        if colors.shape != (2, 3) or not np.all((0 <= colors) & (colors <= 255)):
            raise ValueError(f"Invalid sRGB jacket or tracer for {name}")
        pinned = row.get("pinned", [])
        if (
            not isinstance(pinned, list)
            or any(type(i) is not int or not 0 <= i < len(a) for i in pinned)
            or len(set(pinned)) != len(pinned)
        ):
            raise ValueError(f"Invalid pinned nodes for cord {name}")
        if pinned and not np.allclose(a[pinned], b[pinned], atol=1.0e-7, rtol=0.0):
            raise ValueError(f"Moved a fixed node of cord {name}")
        reference, actual = (np.linalg.norm(np.diff(x, axis=0), axis=1) for x in (a, b))
        if (reference <= 0).any() or np.any(np.abs(actual - reference) > 0.02 * reference):
            raise ValueError(f"Changed length of cord {name}")


def add_cords(b, scene):
    from newton.solvers import mujoco

    check_cords(scene, scene["start"])
    slices = {}
    for name, row in scene.get("cord", {}).items():
        points = np.asarray(scene["start"][name], float)
        # Native Newton fixed particles keep their collision radius and their flex edges.
        pins = set(row.get("pinned", []))
        ids = [
            b.add_particle(
                wp.vec3(*q), wp.vec3(), 0.0 if i in pins else row["node_mass"], radius=row["radius"]
            )
            for i, q in enumerate(points)
        ]
        slices[name] = slice(ids[0], ids[-1] + 1)
        first = len(b.spring_rest_length)
        for a, c in zip(ids, ids[1:]):
            b.add_spring(a, c, 0.0, 0.0, 0.0)
        mujoco.add_flex(
            b,
            springs=range(first, first + len(points) - 1),
            label=name,
            edgeequality=True,
            radius=row["radius"],
            selfcollide="auto",
            friction=(row["mu"], 0.002, 0.0008),
            solref=(0.005, 1.0),
            solimp=(0.0, 0.995, 0.00038, 0.1, 2.0),
        )
    return slices


def unit(v):
    d = np.linalg.norm(v, axis=-1, keepdims=True)
    if np.any(d < 1e-10):
        raise ValueError("Degenerate cord tangent")
    return v / d


def tube(nodes, radius, sides=18):
    """Round the ends of the physical centreline. Transport an orthogonal frame along it."""
    p = np.asarray(nodes, dtype=float)
    edge = unit(np.diff(p, axis=0))
    t = np.vstack([edge[0], unit(edge[1:] + edge[:-1]), edge[-1]])
    a, b = t[:-1], t[1:]
    quats = np.column_stack([np.cross(a, b), 1.0 + (a * b).sum(axis=1)])
    rot = Rotation.from_quat(quats).as_matrix()
    normal = np.empty_like(t)
    ref = [0, 0, 1] if abs(t[0, 2]) < 0.95 else [0, 1, 0]
    normal[0] = unit(np.cross(t[0], ref))
    for i, m in enumerate(rot):
        normal[i + 1] = m @ normal[i]
    theta = np.linspace(0.0, 2 * np.pi, sides + 1)[None, :, None]
    radial = np.cos(theta) * normal[:, None, :] + np.sin(theta) * np.cross(t, normal)[:, None, :]
    # Hemispherical end caps have the same radius as the contact surface.
    end = np.linspace(0, np.pi / 2, 5)[1:]
    phi = np.r_[-end[::-1], np.zeros(len(p)), end][:, None, None]
    loc = np.pad(np.arange(len(p)), 4, mode="edge")
    n = radial[loc] * np.cos(phi) + t[loc, None, :] * np.sin(phi)
    verts = p[loc, None, :] + radius * n
    return verts.reshape(-1, 3).astype("f"), n.reshape(-1, 3).astype("f")


def jacket(length, radius, base, tracer):
    """A braided cotton sheath with one contrasting carrier and whipped ends."""
    width = 160
    height = max(128, int(length * 2600))
    u, v = np.meshgrid(np.arange(width) / width, np.arange(height) / height)
    phase = v * length / (np.pi * 2 * radius)
    f = (u + phase) * 8
    g = (u - phase) * 8
    over = (np.floor(f) + np.floor(g)) % 2 == 0
    fiber = np.where(over, f, g)
    yarn = 0.62 + 0.37 * np.sin(np.pi * (fiber % 1)) ** 0.45 + 0.05 * np.sin(fiber * 31.416)
    rng = np.random.default_rng(307)
    yarn *= 1.0 + rng.normal(0, 0.038, yarn.shape)
    ends = np.minimum(v, 1 - v) * length
    mark = (np.floor(f) % 8 == 1) & over
    wrap = ends < radius * 1.85
    rgb = np.where(mark[:, :, None], tracer, base)
    rgb[wrap] = np.asarray(base) * 0.63
    rgb[(ends < radius * 1.45) & (ends > radius * 1.20)] = tracer
    yarn[wrap] = 0.87 + 0.1 * np.cos(2 * np.pi * ends[wrap] / 0.0014)
    return np.clip(rgb * yarn[:, :, None], 0, 255).astype(np.uint8)
