from functools import cache
from pathlib import Path

import numpy as np
import trimesh
from layout import GOAL, ORIGIN, STOCK, attitude, fixture, mounted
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


def closeup(eye, target, focal):
    return Camera(
        tuple(mounted(eye) * 0.001),
        tuple(mounted(target) * 0.001),
        tuple(fixture().apply([0, 0, 1])),
        fx=focal,
        fy=focal,
    )


CAMERAS = {
    "initial": Camera((0.422, -0.142, 1.41), (0.022, -0.009, 0.060), (0, 1, 0), fx=1460, fy=1460),
    "gear_train": closeup((0, -127, 791), (0, -1, 48), 1465),
    "bridge_and_socket": closeup((520, -117, 305), (115, -7, 59), 1840),
    "bridge_and_crown": closeup((208, -657, 927), (0, -14, 52), 2240),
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
    for name in ("bench", "case", *STOCK):
        layers, hulls, mass = load(name)
        fixed = name in ("bench", "case")
        stock = (
            label == "initial"
            or (label == "gear_train" and name in ("bridge", "crown"))
            or (label == "bridge_and_socket" and name == "crown")
        )
        if name == "bench":
            xyz, quat = ORIGIN, (0, 0, 0, 1)
        elif name == "case":
            xyz, quat = mounted((0, 0, 0)), fixture().as_quat()
        elif stock:
            xyz, quat = STOCK[name], attitude(name).as_quat()
        else:
            xyz, quat = mounted(GOAL[name]), fixture().as_quat()
        scene.mesh(
            name,
            **layers[0],
            xyzw=quat,
            xyz=np.multiply(0.001, xyz),
            fixed=fixed,
            friction=0.55,
            mass=mass,
            hulls=hulls,
        )
        for layer in layers[1:]:
            scene.visual(name, **layer)
    return scene
