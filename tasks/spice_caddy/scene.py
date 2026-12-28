"""Wedged spice carrier. All component meshes use local coordinates in metres."""

import json
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image

from gib.sdk import Camera, Scene

ASSETS = Path(__file__).parent / "assets"


def part(name):
    visual = None
    with np.load(ASSETS / f"{name}.npz") as mesh:
        if "uv" in mesh:
            uv = mesh["uv"]
            uv[:, 1] = 1 - uv[:, 1]
            with Image.open(ASSETS / f"{name}.jpg") as image:
                visual = trimesh.visual.TextureVisuals(uv=uv, image=image.convert("RGB"))
        return trimesh.Trimesh(mesh["v"], mesh["f"], vertex_normals=mesh["n"], visual=visual, process=False)


def setup(label: str) -> Scene:
    cameras = {
        "initial": None,
        "assembled": None,
        "detail": Camera((-0.246, -0.423, 0.256), (0, 0, 0.070), fx=1590, fy=1590),
        "right_end": Camera((0.352, -0.278, 0.360), (0, 0, 0.055), fx=1560, fy=1560),
    }
    scene = Scene(camera=cameras[label])
    layout = json.loads((ASSETS / "layout.json").read_text())
    materials = json.loads((ASSETS / "materials.json").read_text())
    with np.load(ASSETS / "hulls.npz") as colliders:
        for key, obj in layout.items():
            xyzq = obj["initial" if label == "initial" else "assembled"]
            hulls = [trimesh.convex.convex_hull(colliders[name]) for name in obj["hulls"]]
            body = "caddy_" + key
            jar = key in ("pepper", "salt", "paprika")
            shell = key + "_glass" if jar else key
            scene.mesh(
                body,
                part(shell),
                xyz=xyzq[:3],
                xyzw=xyzq[3:],
                mass=obj["mass"],
                hulls=hulls,
                friction=0.72,
                glass_ior=1.49 if jar else None,
                **materials[shell],
            )
            if jar:
                for suffix in ("fill", "cork"):
                    layer = key + "_" + suffix
                    scene.visual(body, part(layer), **materials[layer])
    return scene
