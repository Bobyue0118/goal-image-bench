"""Task author API. Coordinates are metres above the tabletop, quaternions xyzw."""

import re
from dataclasses import dataclass, field
from math import isfinite

import numpy as np


@dataclass(frozen=True, slots=True)
class Camera:
    """A third-person pinhole. Omit focal lengths to inherit the station defaults."""

    eye: tuple
    target: tuple
    up: tuple = (0, 0, 1)
    fx: float | None = None
    fy: float | None = None
    cx: float | None = None
    cy: float | None = None

    def calibration(self, default):
        eye, target, up = np.array([self.eye, self.target, self.up], float)
        if eye.shape != (3,) or not np.isfinite([eye, target, up]).all():
            raise ValueError("Camera requires three finite 3-vectors")

        def unit(v):
            if np.linalg.norm(v) < 1.0e-9:
                raise ValueError("Degenerate camera direction or up vector")
            return v / np.linalg.norm(v)

        z = unit(target - eye)
        x = unit(np.cross(z, up))
        R = np.stack((x, np.cross(z, x), z), axis=1)
        K = np.array(default["K"], float)
        for i, j, value in ((0, 0, self.fx), (1, 1, self.fy), (0, 2, self.cx), (1, 2, self.cy)):
            if value is not None:
                K[i, j] = value
        if min(K[0, 0], K[1, 1]) <= 0 or not np.isfinite(K).all():
            raise ValueError("Invalid third-person intrinsics")
        return dict(default, C=eye.tolist(), K=K.tolist(), R=R.tolist())


@dataclass(slots=True)
class Scene:
    camera: Camera | None = None
    objects: dict = field(default_factory=dict, init=False)
    solver_substeps: int = 1

    def _add(self, name, kind, **data):
        if (
            not re.fullmatch("[A-Za-z][A-Za-z0-9_]*", name)
            or name in self.objects
            or name.startswith(("panda_", "left_", "right_"))
            or name in {"table", "pedestal", "camera_link", "world"}
        ):
            raise ValueError(f"Reserved, repeated or invalid name {name!r}")
        self.objects[name] = dict(kind=kind, **data)

    def mesh(
        self,
        name,
        mesh,
        *,
        xyz,
        mass,
        xyzw=(0, 0, 0, 1),
        color=(0.5, 0.5, 0.5),
        friction=0.6,
        hulls=None,
        fixed=False,
        roughness=0.6,
        metallic=0.0,
        glass_ior=None,
    ):
        """A trimesh.Trimesh in local coordinates, with optional convex collision parts."""
        if not isfinite(mass) or mass <= 0 or not isfinite(friction) or friction < 0:
            raise ValueError("Use positive mass and nonnegative friction")
        self._add(
            name,
            "mesh",
            mesh=mesh,
            xyz=xyz,
            xyzw=xyzw,
            color=color,
            mass=mass,
            friction=friction,
            hulls=hulls,
            fixed=fixed,
            roughness=roughness,
            metallic=metallic,
            glass_ior=glass_ior,
            visuals=[],
        )

    def visual(self, name, mesh, *, color=(1, 1, 1), roughness=0.6, metallic=0.0, glass_ior=None):
        """Attach another surface in the rigid body's local frame, without adding mass or contacts."""
        body = self.objects.get(name)
        if body is None or body["kind"] != "mesh":
            raise ValueError(f"Expected an existing rigid body for {name}")
        body["visuals"].append(
            dict(mesh=mesh, color=color, roughness=roughness, metallic=metallic, glass_ior=glass_ior)
        )

    def box(self, name, size, **kw):
        import trimesh

        if np.shape(size) != (3,) or min(size) <= 0:
            raise ValueError("Expected positive box dimensions")
        self.mesh(name, trimesh.creation.box(extents=size), **kw)
        self.objects[name]["box"] = np.asarray(size, float) / 2

    def rope(self, name, nodes, *, radius, node_mass, friction=0.6, color=(160, 160, 160), pinned=()):
        self._add(
            name,
            "cord",
            nodes=nodes,
            radius=radius,
            node_mass=node_mass,
            mu=friction,
            color_srgb=color,
            tracer_srgb=color,
            pinned=list(pinned),
        )

    def cloth(self, name, nodes, triangles, *, color=(160, 160, 160), **material):
        colors = np.broadcast_to(color, (len(triangles), 3)).tolist()
        self._add(name, "cloth", nodes=nodes, triangles=triangles, colors=colors, **material)
