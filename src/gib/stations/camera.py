"""Fixed station sensors. Only the external pinhole is task configurable."""

import json
from pathlib import Path

import numpy as np
import warp as wp
from newton.sensors import SensorCamera
from scipy.spatial.transform import Rotation
from simple_rua_envs.yam import FORWARD, SIDES
from yam_arena import station

from gib.runtime.world import xf

ASSETS = Path(__file__).parent / "panda"
TABLE_Z = 0.74


def external(station_id, camera):
    if station_id == "franka":
        default = json.loads((ASSETS / "rig.json").read_text())["robot"]["camera"]
    else:
        top = station.rig().top_cam
        lens = top.lens
        r = FORWARD * Rotation.from_quat(top.rot_xyzw)
        default = dict(
            image_size_px=[1280, 720],
            C=(FORWARD.apply(top.pos) + [0.0, -0.30, -station.TABLE_TOP]).tolist(),
            R=(r.as_matrix() * [1, -1, -1]).tolist(),
            K=[[2 * lens.fx, 0, 2 * lens.cx], [0, 2 * lens.fy, 2 * lens.cy], [0, 0, 1]],
            convention="External view in table coordinates, right/down/forward.",
        )
    if camera is None:
        return default
    from gib.sdk import Camera

    if type(camera) is not Camera:
        raise ValueError("Only a third-person Camera is configurable")
    return camera.calibration(default)


class Sensors:
    def __init__(self, world):
        self.world = world
        m = world.model
        m.bvh_build_shapes(world.state, backend="warp")
        mode = SensorCamera.DeformableSurfaceMode
        self.camera = c = SensorCamera(
            m,
            backend="warp",
            deformable_surface_mode=(mode.VISUAL_ONLY if world.meta.get("cloth") else mode.BOTH),
        )
        c.create_default_light(direction=wp.vec3(0.36, 0.3, -0.88), color=(0.63, 0.61, 0.59))
        c.set_ambient_light((0.42, 0.44, 0.47), (0.23, 0.22, 0.22))
        cfg = c.default_render_config
        cfg.enable_shadows = cfg.enable_textures = True
        cfg.enable_backface_culling = False
        if world.meta.get("cord"):
            cfg.enable_particles = False
        self.yam = world.meta["robot"] == "yam"
        self.device = m.device
        self.external = None
        if self.yam:
            rig = station.rig()
            self.mounts = [rig.wrist_cams[s] for s in SIDES]
            self.hands = [world.links[s + "/gripper"] for s in SIDES]
            self.wrists = wp.empty(2, dtype=wp.transform, device=m.device)
            self.ids = wp.zeros(2, dtype=wp.int32, device=m.device)
            lens = self.mounts[0].lens
            self.rays = c.compute_camera_rays_pinhole_opencv(
                640, 360, lens.fx, lens.fy, lens.cx, lens.cy, device=m.device
            )
            self.hand_image = c.allocate_image_color(2, 640, 360)

    def set_external(self, cal):
        if self.external == cal:
            return
        self.external = cal
        self.width, self.height = cal["image_size_px"]
        K = np.asarray(cal["K"])
        q = Rotation.from_matrix(np.array(cal["R"]) * [1, -1, -1]).as_quat()
        center = np.asarray(cal["C"]) + [0.0, 0.0, TABLE_Z]
        self.fixed = wp.array([xf(np.r_[center, q])], dtype=wp.transform, device=self.device)
        self.camera_rays = self.camera.compute_camera_rays_pinhole_opencv(
            self.width, self.height, K[0, 0], K[1, 1], K[0, 2], K[1, 2], device=self.device
        )
        self.image = self.camera.allocate_image_color(1, self.width, self.height)

    def rgb(self, cal):
        self.set_external(cal)
        w = self.world
        w.model.bvh_refit_shapes(w.state, backend="warp")
        self.camera.update(w.state, self.fixed, self.camera_rays, color_image=self.image)
        top = self.image.numpy().view(np.uint8).reshape(self.height, self.width, 4)[:, :, :3]
        if not self.yam:
            return top.copy()
        poses = []
        for q, mount in zip(w.state.body_q.numpy()[self.hands], self.mounts, strict=True):
            r = Rotation.from_quat(q[3:])
            poses.append(
                np.r_[q[:3] + r.apply(mount.pos), (r * Rotation.from_quat(mount.rot_xyzw)).as_quat()]
            )
        self.wrists.assign(np.asarray(poses, dtype=np.float32))
        self.camera.update(
            w.state, self.wrists, self.rays, world_indices=self.ids, color_image=self.hand_image
        )
        hands = self.hand_image.numpy().view(np.uint8).reshape(2, 360, 640, 4)
        return np.vstack((top, np.hstack(hands)[:, :, :3]))
