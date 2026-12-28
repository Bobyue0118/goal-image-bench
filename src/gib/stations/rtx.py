"""Newton ViewerRTX synchronous RGB capture from one stage and one physics sample."""

import numpy as np
import ovrtx
from newton.viewer import ViewerRTX
from pxr import Gf, Sdf
from scipy.spatial.transform import Rotation
from simple_rua_envs.yam import SIDES
from yam_arena import station

from .camera import TABLE_Z, external
from .materials import lighting, prepare_model, tabletop

LENS = "omni:lensdistortion:opencvPinhole:"


def optics(fx, fy, cx, cy):
    return {LENS + k: float(v) for k, v in dict(fx=fx, fy=fy, cx=cx, cy=cy).items()}


def pinhole(prim, width, height, params):
    # A plain USD aperture implicitly ties fy to fx in RTX. Author the full OpenCV K.
    prim.SetMetadata(
        "apiSchemas", Sdf.TokenListOp.Create(prependedItems=["OmniLensDistortionOpenCvPinholeAPI"])
    )
    types = Sdf.ValueTypeNames
    prim.CreateAttribute("omni:lensdistortion:model", types.Token).Set("opencvPinhole")
    prim.CreateAttribute(LENS + "imageSize", types.Int2).Set(Gf.Vec2i(width, height))
    for k, v in params.items():
        prim.CreateAttribute(k, types.Float).Set(v)
    for k in ("k1", "k2", "k3", "k4", "k5", "k6", "p1", "p2", "s1", "s2", "s3", "s4"):
        prim.CreateAttribute(LENS + k, types.Float).Set(0.0)


def matrix(position, rotation):
    m = np.eye(4)
    m[:3, :3] = rotation.T
    m[3, :3] = position
    return m


class Sensors(ViewerRTX):
    """A pinhole and optional wrist pair. Every frame is a single OVRTX step."""

    def __init__(self, world):
        self.world = world
        self.mounts = []
        self.hands = []
        yam = world.meta["robot"] == "yam"
        if yam:
            rig = station.rig()
            self.mounts = [rig.wrist_cams[s] for s in SIDES]
            self.hands = [world.links[s + "/gripper"] for s in SIDES]
        self.cal = external("dual_yam" if yam else "franka", None)
        self.frame = 0
        prepare_model(world)
        w, h = self.cal["image_size_px"]
        super().__init__(width=w, height=h, headless=True, async_rendering=False, environment="none")
        self.set_model(world.model)
        self.show_particles = self.show_triangles = False
        self.show_deformable_visual_meshes = True

    def _compute_camera_matrix(self):
        return matrix(np.asarray(self.cal["C"]) + [0, 0, TABLE_Z], np.asarray(self.cal["R"]) * [1, -1, -1])

    def _external_lens(self):
        (fx, _, cx), (_, fy, cy), _ = self.cal["K"]
        return optics(fx, fy, cx, cy)

    def _add_camera_lights_and_render_product(self):
        super()._add_camera_lights_and_render_product()
        layer = self.stage.GetRootLayer()
        top = self.stage.GetPrimAtPath(self._camera_prim_path)
        rp = self.stage.GetPrimAtPath(self._render_product_path)
        rp.GetAttribute("omni:rtx:dlss:frameGeneration").Set(False)
        self.paths = [self._camera_prim_path]
        self.outputs = [self._render_product_path]
        self.lens = self._external_lens()
        pinhole(top, *self.cal["image_size_px"], self.lens)
        for i, mount in enumerate(self.mounts):
            cam = f"{self._camera_prim_path}_wrist{i}"
            product = f"{self._render_product_path}_wrist{i}"
            Sdf.CopySpec(layer, self._camera_prim_path, layer, cam)
            Sdf.CopySpec(layer, self._render_product_path, layer, product)
            lens = mount.lens
            pinhole(
                self.stage.GetPrimAtPath(cam),
                lens.width,
                lens.height,
                optics(lens.fx, lens.fy, lens.cx, lens.cy),
            )
            p = self.stage.GetPrimAtPath(product)
            p.GetRelationship("camera").SetTargets([Sdf.Path(cam)])
            p.GetAttribute("resolution").Set(Gf.Vec2i(lens.width, lens.height))
            self.paths.append(cam)
            self.outputs.append(product)
        settings = self.stage.GetPrimAtPath("/Render/OmniverseGlobalRenderSettings")
        settings.GetRelationship("products").SetTargets([Sdf.Path(p) for p in self.outputs])
        tabletop(self.stage, self.world)
        lighting(self.stage)

    def _update_ovrtx_camera(self):
        mats = [self._compute_camera_matrix()]
        if self.hands:
            poses = self.world.state.body_q.numpy()[self.hands]
            for q, mount in zip(poses, self.mounts, strict=True):
                r = Rotation.from_quat(q[3:])
                mats.append(
                    matrix(q[:3] + r.apply(mount.pos), (r * Rotation.from_quat(mount.rot_xyzw)).as_matrix())
                )
        self._write_runtime_attribute(self.paths, "omni:xform", np.stack(mats), is_matrix=True)
        lens = self._external_lens()
        if lens != self.lens:
            for k, v in lens.items():
                self._write_runtime_attribute([self._camera_prim_path], k, np.array([v], np.float32))
            self.lens = lens

    def _build_flat_shape_arrays(self):
        super()._build_flat_shape_arrays()
        # Newton caches local transforms for rigid shapes. Cord segments change length and pose.
        self.cord_ids = [i for ids in self.world.segments.values() for i in ids]
        if self.cord_ids:
            paths = {}
            for batch in self._shape_instances.values():
                if batch.name in self._instance_prim_paths:
                    paths.update(zip(batch.model_shapes, self._instance_prim_paths[batch.name], strict=True))
            self.cord_paths = [paths[i] for i in self.cord_ids]

    def _update_ovrtx_transforms(self):
        super()._update_ovrtx_transforms()
        if self.cord_ids:
            m = self.world.model
            q = m.shape_transform.numpy()[self.cord_ids]
            scale = m.shape_scale.numpy()[self.cord_ids]
            mats = np.tile(np.eye(4), (len(q), 1, 1))
            mats[:, :3, :3] = Rotation.from_quat(q[:, 3:]).as_matrix().transpose(0, 2, 1) * scale[:, :, None]
            mats[:, 3, :3] = q[:, :3]
            self._write_runtime_attribute(self.cord_paths, "omni:xform", mats, is_matrix=True)

    def _render_and_display(self):
        self._render_products = self._rtx.step(
            render_products=set(self.outputs), delta_time=1 / 30, ordinal=self._ovstage_ordinal
        )

    def _read(self, path):
        (frame,) = self._render_products[path].frames
        color = self._get_ldr_color_render_var(frame)
        with color.map(device=ovrtx.Device.CPU) as mapping:
            return np.from_dlpack(mapping)[:, :, :3].copy()

    def rgb(self, cal, *, settle=False):
        self.cal = cal
        for _ in range(24 if settle else 1):
            self.begin_frame(self.frame / 30)
            self.log_state(self.world.state)
            self.end_frame()
            self.frame += 1
        top, *hands = (self._read(p) for p in self.outputs)
        return np.vstack((top, np.hstack(hands))) if hands else top

    def close(self):
        self.stage = None
        super().close()
