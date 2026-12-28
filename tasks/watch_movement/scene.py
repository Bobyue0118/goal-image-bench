from functools import cache
from pathlib import Path

import numpy as np
import trimesh
from layout import GOAL, ORIGIN, SEATS, STOCK, attitude
from PIL import Image

from gib.sdk import Camera, Scene

ASSETS = Path(__file__).parent / "assets"
# Physical repeat lengths and offsets for the machined finishes.
FINISHES = {
    "mat": (156, 0, 0),
    "perlage": (285, 0, 0),
    "circular": (104, 0, 0),
    "geneva": (256, 36, -24),
}
CAMERAS = {
    "initial": Camera((0.041, -0.49, 1.376), (0.041, -0.009, 0.043), fx=1800, fy=1800),
    "gear_train": Camera((0, -0.155, 0.799), (0, -0.029, 0.056), fx=1465, fy=1465),
    "bridge_and_socket": Camera((0.52, -0.145, 0.313), (0.115, -0.035, 0.067), fx=1840, fy=1840),
    "bridge_and_crown": Camera((0.208, -0.685, 0.935), (0, -0.042, 0.060), fx=2240, fy=2240),
}


@cache
def load(name):
    with np.load(ASSETS / f"{name}.npz") as data:
        layers = []
        for i, (r, g, b, roughness, metallic) in enumerate(data["materials"]):
            mesh = trimesh.Trimesh(data[f"v{i}"], data[f"f{i}"], vertex_normals=data[f"n{i}"], process=False)
            if f"type{i}" in data and (tag := str(data[f"type{i}"])) in FINISHES:
                period, x, y = FINISHES[tag]
                uv = (mesh.vertices[:, :2] * 1000 - (x, y)) / period * (1, -1) + 0.5
                with Image.open(ASSETS / (tag + ".png")) as image:
                    mesh.visual = trimesh.visual.TextureVisuals(uv=uv, image=image.copy())
            layers.append(dict(mesh=mesh, color=(r, g, b), roughness=roughness, metallic=metallic))
        hulls = [trimesh.Trimesh(v, process=False) for v in np.split(data["vertices"], data["cuts"])]
        return layers, hulls, float(data["kg"])


def setup(label: str) -> Scene:
    scene = Scene(camera=CAMERAS[label])
    for name in ("bench", *STOCK):
        layers, hulls, mass = load(name)
        fixed = name == "bench"
        if fixed:
            xyz = ORIGIN
        elif (
            label == "initial"
            or (label == "gear_train" and name in ("bridge", "crown"))
            or (label == "bridge_and_socket" and name == "crown")
        ):
            xyz = STOCK[name]
        else:
            xyz = np.add(ORIGIN, GOAL[name])
        scene.mesh(
            name,
            **layers[0],
            xyzw=attitude(name).as_quat() if label == "initial" and name in SEATS else (0, 0, 0, 1),
            xyz=np.multiply(0.001, xyz),
            fixed=fixed,
            friction=0.55,
            mass=mass,
            hulls=hulls,
        )
        for layer in layers[1:]:
            scene.visual(name, **layer)
    return scene
