"""Fixed station sensors. Only the external pinhole is task configurable."""

import json
from pathlib import Path

from scipy.spatial.transform import Rotation
from simple_rua_envs.yam import FORWARD
from yam_arena import station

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
