"""Triangulated fabrics, shared by the CPU flex solver and calibrated cameras."""

import numpy as np
import warp as wp


def fold_limits(nodes, triangles, radius, scale, *, rise=0.48, compression=1.0):
    """Lower bounds in metres for opposite vertices across interior hinges.

    At zero opening angle the vertices are separated by the difference in
    altitudes and the offset along the hinge. Add clearance normal to that
    fully folded configuration. The bounds only use rest geometry.
    """
    p = np.asarray(nodes, float)
    across = {}
    for tri in triangles:
        for i, q in enumerate(tri):
            edge = tuple(sorted((int(tri[i - 1]), int(tri[i - 2]))))
            across.setdefault(edge, []).append(int(q))
    limits = {}
    for (u, v), ends in across.items():
        if len(ends) != 2:
            continue
        a, b = sorted(ends)
        if (a, b) in across:
            continue
        edge = p[v] - p[u]
        direction = edge / np.linalg.norm(edge)
        offset = p[[a, b]] - p[u]
        axial = offset @ direction
        h1, h2 = np.linalg.norm(offset - axial[:, None] * direction, axis=1)
        folded = np.hypot(axial[0] - axial[1], h1 - h2)
        altitude = np.sqrt(h1 * h2)
        gap = np.clip(2 * radius * scale, rise * altitude, 1.15 * altitude)
        limit = np.hypot(compression * folded, gap)
        # Never preload a hinge already bent in the material pattern.
        if limit <= 0.97 * np.linalg.norm(p[a] - p[b]):
            limits[a, b] = max(limits.get((a, b), 0.0), float(limit))
    return limits


def material(piece):
    a, b = (np.asarray(piece[k], float) for k in ("start", "goal"))
    faces = np.asarray(piece["triangles"])
    colors = np.asarray(piece["colors"])
    if (
        a.ndim != 2
        or a.shape[1] != 3
        or len(a) < 3
        or a.shape != b.shape
        or not np.isfinite([a, b]).all()
        or faces.ndim != 2
        or faces.shape[1] != 3
        or faces.dtype.kind not in "iu"
        or not np.array_equal(np.unique(faces), np.arange(len(a)))
        or colors.shape != faces.shape
        or colors.dtype.kind not in "iuf"
        or not np.all((0 <= colors) & (colors <= 255))
    ):
        raise ValueError("Invalid fabric mesh or per-triangle sRGB")
    if len(np.unique(np.sort(faces, axis=1), axis=0)) != len(faces):
        raise ValueError("Repeated cloth triangle")
    edges = np.stack([faces, np.roll(faces, 1, axis=1)], axis=-1).reshape(-1, 2)
    u, v = edges.T
    length = np.linalg.norm(a[u] - a[v], axis=1)
    if (length <= 0).any() or (abs(np.linalg.norm(b[u] - b[v], axis=1) / length - 1) > 0.02).any():
        raise ValueError("Goal changes textile edge length by more than 2%")
    if np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)[1].max() > 2:
        raise ValueError("Non-manifold cloth edge")
    p, q, r = a[faces.T]
    area = np.linalg.norm(np.cross(q - p, r - p), axis=1) / 2
    if (area < 1e-10).any():
        raise ValueError("Degenerate cloth triangle")
    defaults = dict(mu=0.61, density=0.54, young=40000.0, thickness=0.0027, damping=0.001, radius=0.003)
    params = {k: float(piece.get(k, v)) for k, v in defaults.items()}
    if not all(np.isfinite(x) and x > 0 for x in params.values()):
        raise ValueError("Invalid fabric material")
    masses = np.bincount(faces.ravel(), np.repeat(area * params["density"] / 3, 3))
    if "fold" in piece:
        limits = fold_limits(a, faces, params["radius"], **piece["fold"])
        params["fold_limits"] = [[i, j, length] for (i, j), length in limits.items()]
    if "garment" in piece:
        params["garment"] = piece["garment"]
    return dict(
        **params, triangles=faces.tolist(), colors=colors.astype("uint8").tolist(), masses=masses.tolist()
    )


def _surface(nodes, faces, row):
    """Material-space UVs. The grain and seam follow the particle mesh."""
    from PIL import Image, ImageDraw
    from scipy.ndimage import distance_transform_edt

    garment = row.get("garment", {})
    if garment.get("kind") == "printed":
        uv = np.asarray(garment["uv"], dtype=np.float32)
        if uv.shape != (len(nodes), 2) or not np.all((0 <= uv) & (uv <= 1)):
            raise ValueError("Expected one normalized (u,v) pair per fabric vertex")
        with Image.open(garment["texture"]) as image:
            texture = np.asarray(image.convert("RGB"))
        return uv[faces.ravel()], texture
    palette, index = np.unique(row["colors"], axis=0, return_inverse=True)
    size = 640
    start = nodes[:, :2]
    scale = (size - 16) / np.ptp(start, axis=0).max()
    coords = (start - start.min(axis=0)) * scale + 8
    rng = np.random.default_rng(47)
    j, i = np.indices((size, size), dtype=np.float32)
    weft = 2.6 * np.sin(2.2 * i) * np.cos(2.4 * j) + rng.normal(0, 4.2, (size, size))
    for grid, strength in [((45, 640), 2.4), ((640, 60), 1.9), ((22, 22), 1.8)]:
        noise = Image.fromarray(rng.normal(0, strength, grid).astype("f"))
        weft += np.asarray(noise.resize((size, size), Image.Resampling.BILINEAR))
    panel = faces[: len(faces) // 2] if garment else faces
    edges = np.stack([panel, np.roll(panel, 1, axis=1)], axis=-1).reshape(-1, 2)
    edges, n = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    mask = Image.new("L", (size, size), 1)
    pen = ImageDraw.Draw(mask)
    for edge in edges[n == 1]:
        pen.line(coords[edge].ravel().tolist(), fill=0)
    mm = distance_transform_edt(np.asarray(mask)) / scale * 1000
    seam = 7 * np.exp(-(((mm - 3) / 1.6) ** 2)) - 17 * np.exp(-(((mm - 5.8) / 0.85) ** 2))
    seam += (4 * np.sin(0.43 * i + 0.28 * j) - 10) * np.exp(-mm / 5)
    if garment:
        seam -= 9 * np.exp(-(((mm - 8.5) / 0.8) ** 2))
        seam += 3.0 * np.cos(i * 0.082 + j * 0.053) * np.exp(-mm / 25)
    field = weft + seam
    panels = [field.copy() for _ in palette]
    if garment:
        front = panels[index.ravel()[0]]
        x = (i - 8) / scale * 1000 - np.ptp(start[:, 0]) * 500
        y = (j - 8) / scale * 1000 + np.min(start[:, 1]) * 1000
        kind = garment["kind"]
        if kind == "gi":
            # Cross-over lapel and parallel rows of topstitching.
            for sign in [-1, 1]:
                band = x * sign - (y - 73) * 0.83
                visible = (y > 73) if sign < 0 else (y > -53)
                width = np.abs(band)
                stitches = sum(np.exp(-(((band - shift) / 0.9) ** 2)) for shift in (-9, -4, 1, 6, 11))
                front += visible * (
                    10 * (width < 13) - 33 * np.exp(-(((width - 14) / 1.8) ** 2)) - 11 * stitches
                )
        elif kind == "tee":
            neck = (abs(x) < 55) & (y > 121)
            front -= neck * (mm < 12) * (21 + 6 * np.cos(x * 2.5))
            front += neck * 8 * np.exp(-(((mm - 12) / 1.4) ** 2))
        elif kind == "pants":
            front += (y > 117) * (-13 + 5 * np.sin(1.3 * x))
            front -= 21 * np.exp(-(((y - 117) / 1.4) ** 2))
        elif kind == "sock":
            front -= (x > 151) * (13 + 8 * np.sin(1.2 * y))
    tex = np.vstack(
        [
            np.clip(rgb + panel[:, :, None], 0, 255).astype("uint8")
            for rgb, panel in zip(palette, panels, strict=True)
        ]
    )
    uv = coords[faces.ravel()] / size
    uv[:, 1] = 1 - (uv[:, 1] + np.repeat(index.ravel(), 3)) / len(palette)
    return uv, tex


def add_fabrics(builder, scene, render):
    from newton.solvers import mujoco

    spans = {}
    for name, row in scene["cloth"].items():
        nodes = np.asarray(scene["start"][name])
        faces = np.asarray(row["triangles"])
        ids = np.array(
            [
                builder.add_particle(wp.vec3(*p), wp.vec3(), m, radius=row["radius"])
                for p, m in zip(nodes, row["masses"], strict=True)
            ]
        )
        first = len(builder.tri_indices)
        for face in ids[faces]:
            builder.add_triangle(*map(int, face), tri_ke=0.0, tri_ka=0.0, tri_kd=0.0)
        if render:
            uv, texture = _surface(nodes, faces, row)
            builder.add_deformable_visual_mesh(
                nodes[faces.ravel()],
                np.arange(faces.size),
                kind="particle",
                parent=ids[faces.ravel()],
                uvs=uv,
                texture=texture,
                label=name,
            )
        else:
            mujoco.add_flex(
                builder,
                triangles=range(first, first + len(faces)),
                label=name,
                edgeequality=True,
                young=row["young"],
                poisson=0.25,
                damping=row["damping"],
                elastic2d="bend",
                thickness=row["thickness"],
                radius=row["radius"],
                selfcollide="auto",
                friction=(row["mu"], 0.00025, 0.00005),
                solref=(0.005, 1.0),
                solimp=(0.0, 0.995, 0.00038, 0.1, 2.0),
            )
        spans[name] = slice(ids[0], ids[-1] + 1)
    return spans
