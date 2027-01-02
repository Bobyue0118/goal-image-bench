"""Seven loose cards, seven loose chips and a fixed felt surface."""

import art
import layout as g
import numpy as np
import trimesh

from gib.sdk import Camera, Scene

LIVE = Camera((0.016, -0.69, 0.521), (0.0, -0.092, 0.057), fx=1350, fy=1350)
CAMERAS = {
    "from_left": Camera((-0.245, -0.39, 0.195), (0, -0.085, 0.097), fx=1150, fy=1150),
    "from_right": Camera((0.245, -0.39, 0.195), (0, -0.085, 0.097), fx=1150, fy=1150),
}


def print_box(scene, name, image, card=False):
    """Texture the box's flat-shaded triangles, preserving its native box collider."""
    mesh = scene.objects[name]["mesh"]
    # The SDK expands box vertices per triangle to give the edges hard normals.
    x, y, z = (mesh.triangles / mesh.extents).reshape(-1, 3).T
    face = np.repeat(mesh.face_normals[:, 2], 3)
    if card:
        u = np.where(face > 0, 0.5 - y, 0.5 + y).clip(0.005, 0.995)
        u = (u + (face < 0)) / 2
        v = np.where(face == 0, art.H + 32 - 60 * z, (0.5 - x).clip(0.005, 0.995) * art.H)
    else:
        # The final strip of the felt atlas wraps the vertical binding.
        end = np.repeat(mesh.face_normals[:, 0] != 0, 3)
        u = 0.5 + np.where(end, y, x)
        v = np.where(face == 0, art.FELT_H + 16 - 30 * z, (0.5 - y) * art.FELT_H)
    v /= image.height
    mesh.visual = trimesh.visual.TextureVisuals(uv=np.column_stack((u, v)), image=image)


def setup(label):
    scene = Scene(camera=CAMERAS.get(label, LIVE))
    scene.box(
        "felt",
        (0.78, 0.548, g.MAT * 0.001),
        xyz=(0, 0.016, g.MAT * 0.0005),
        mass=1,
        fixed=True,
        friction=0.95,
        color=(1, 1, 1),
        roughness=0.96,
    )
    print_box(scene, "felt", art.felt())
    # Soft fill from camera right to bring out the inner suit indices under the span.
    scene.light(
        "felt",
        xyz=(0.36, -0.68, 0.46),
        radius=0.21,
        xyzw=g.R.from_euler("xy", [49, 43], degrees=True).as_quat(),
        color=(1, 0.96, 0.9),
        intensity=1200,
    )
    poses = g.poses(label)
    for name, card in zip(g.NAMES, g.CARDS, strict=True):
        centre, rotation = poses[name]
        scene.box(
            name,
            np.array([g.LENGTH, g.WIDTH, g.THICKNESS]) / 1000,
            xyz=centre / 1000,
            xyzw=rotation.as_quat(),
            mass=0.00175,
            friction=0.70,
            color=(1, 1, 1),
            roughness=0.52,
        )
        print_box(scene, name, art.card_texture(*card), card=True)
    # Chips are free bodies. They stay on the perimeter and provide no support
    # in the goal. Planar UVs continue the spots down the straight edges.
    colors = (art.NAVY, (136, 28, 45), (42, 46, 59))
    for i, name in enumerate(g.CHIPS):
        centre, rotation = g.deal(i)[1]
        chip = trimesh.creation.cylinder(
            radius=g.CHIP_DIAMETER / 2000,
            height=g.CHIP_HEIGHT / 1000,
            sections=48,
        )
        uv = 0.5 + chip.vertices[:, :2] * (0.998 * 1000 / g.CHIP_DIAMETER)
        chip.visual = trimesh.visual.TextureVisuals(uv=uv, image=art.chip_texture(colors[i % 3]))
        scene.mesh(
            name,
            chip,
            xyz=centre / 1000,
            xyzw=rotation.as_quat(),
            mass=0.012,
            friction=0.85,
            color=(1, 1, 1),
            roughness=0.48,
        )
    return scene
