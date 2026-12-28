"""Synchronous RGB capture from Isaac Sim RTX. Newton owns every simulation state."""

import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation
from simple_rua_envs.yam import SIDES
from yam_arena import station

from gib.registry.evidence import ISAAC

from .camera import TABLE_Z, external
from .stage import export, matrices


def command():
    default = Path(sys.prefix).parent / ".venv-isaac/bin/python"
    python = Path(os.environ.get("GIB_ISAAC_PYTHON", default)).absolute()
    if not os.access(python, os.X_OK):
        raise RuntimeError(
            f"Missing Isaac Sim interpreter {python}. See CONTRIBUTING.md or set GIB_ISAAC_PYTHON"
        )
    return [str(python), "-P", "-u", str(Path(__file__).with_name("isaac.py")), json.dumps(ISAAC)]


def check_runtime():
    subprocess.run(command(), check=True)


def intrinsics(cal):
    (fx, _, cx), (_, fy, cy), _ = cal["K"]
    return fx, fy, cx, cy


class Sensors:
    """One long-lived Kit process for the external camera and both YAM wrists."""

    def __init__(self, world):
        cmd = command()
        self.world = world
        self.mounts, self.hands = [], []
        yam = world.meta["robot"] == "yam"
        cal = external("dual_yam" if yam else "franka", None)
        w, h = cal["image_size_px"]
        cameras = {"/root/external": (w, h, *intrinsics(cal))}
        if yam:
            rig = station.rig()
            for side in SIDES:
                mount = rig.wrist_cams[side]
                self.mounts.append(mount)
                self.hands.append(world.links[side + "/gripper"])
                k = mount.lens
                cameras[f"/root/{side}"] = (k.width, k.height, k.fx, k.fy, k.cx, k.cy)
            h += k.height
        self.shape = (h, w, 3)
        self.segments = [i for ids in world.segments.values() for i in ids]
        folder = world.folder.resolve().parent / "renderer"
        folder.mkdir(exist_ok=True)
        meta = export(world, folder, self.segments, cameras)
        self.cloth = [world.cords[name] for name in meta["cloth"]]
        (folder / "stage.json").write_text(json.dumps(meta))
        self.log = folder / "isaac.log"
        self.reset = True
        self.socket, child = socket.socketpair()
        gpu = os.environ.get("GIB_ISAAC_GPU", "0")
        env = os.environ.copy()
        for name in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "WARP_CACHE_PATH"):
            env.pop(name, None)
        with child, self.log.open("wb") as log:
            self.worker = subprocess.Popen(
                [*cmd, str(child.fileno()), gpu],
                pass_fds=(child.fileno(),),
                env=env,
                cwd=folder,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        self.socket.settimeout(600)
        self.stream = self.socket.makefile("rb")
        try:
            if self.stream.read(1) != b"K":
                raise RuntimeError(f"Isaac Sim initialization failed. See {self.log}")
        except BaseException:
            self.close()
            raise

    def reset_history(self):
        # Clear history only once all transforms and points at the restored time are in place.
        self.reset = True

    def rgb(self, cal, *, settle=False):
        world = self.world
        poses = world.state.body_q.numpy()
        transforms = [matrices(poses)]
        if self.segments:
            model = world.model
            transforms.append(
                matrices(
                    model.shape_transform.numpy()[self.segments], model.shape_scale.numpy()[self.segments]
                )
            )
        cams = np.tile(np.eye(4), (1 + len(self.hands), 1, 1))
        cams[0, :3, :3] = (np.asarray(cal["R"]) * [1, -1, -1]).T
        cams[0, 3, :3] = np.asarray(cal["C"]) + [0, 0, TABLE_Z]
        for i, (index, mount) in enumerate(zip(self.hands, self.mounts, strict=True), 1):
            q = poses[index]
            r = Rotation.from_quat(q[3:])
            cams[i, :3, :3] = (r * Rotation.from_quat(mount.rot_xyzw)).as_matrix().T
            cams[i, 3, :3] = q[:3] + r.apply(mount.pos)
        transforms.append(cams)
        mode = b"S" if settle else b"R" if self.reset else b"F"
        packet = (
            mode + np.asarray(intrinsics(cal), dtype="<f8").tobytes() + np.concatenate(transforms).tobytes()
        )
        if self.cloth:
            particles = world.state.particle_q.numpy()
            packet += b"".join(particles[span].tobytes() for span in self.cloth)
        try:
            self.socket.sendall(packet)
            data = self.stream.read(int(np.prod(self.shape)))
            if len(data) != np.prod(self.shape):
                raise EOFError("Incomplete RGB buffer")
        except (OSError, EOFError) as exc:
            raise RuntimeError(f"Isaac Sim capture failed. See {self.log}") from exc
        self.reset = False
        return np.frombuffer(data, np.uint8).reshape(self.shape)

    def close(self):
        self.stream.close()
        self.socket.close()
        try:
            self.worker.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.worker.kill()
            self.worker.wait()
            raise
