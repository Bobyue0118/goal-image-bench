import json

from pydantic import Field
from simple_rua.tools.catalog import Arguments, ToolSpec

from .base import Embodiment, PoseIK, waypoints


class Grip(Arguments):
    width: float = Field(ge=0, le=0.08)


class Franka(Embodiment):
    rewindable = True
    tools = {
        "move_j": ToolSpec(waypoints(7), "Move through absolute 7-joint waypoints in radians.", True),
        "move_l": ToolSpec(waypoints(7), "Straight TCP segments [x,y,z,qw,qx,qy,qz], metres.", True),
        "move_xyzyaw": ToolSpec(waypoints(4), "Top-down TCP segments [x,y,z,yaw_degrees], metres.", True),
        "gripper": ToolSpec(Grip, "Set total finger gap in metres.", True),
        "solve_ik": ToolSpec(PoseIK, "TCP IK without motion. Use yaw in degrees or quat_wxyz."),
    }

    def describe(self, world):
        from gib.stations.camera import ASSETS

        return json.loads((ASSETS / "rig.json").read_text())["robot"]

    def external(self):
        return self.describe(None)["camera"]

    def create_controller(self, folder, output, stop):
        from simple_rua_envs.panda.robot import DEFAULT_GRIPPER

        from gib.runtime.controller import Controller, load

        return Controller(load(folder), DEFAULT_GRIPPER, output, stop)

    def assets(self, data):
        data.update(robot="panda", yam_rack=False)
        return lambda f: f.name != "scene.json"

    def visual_world(self, folder):
        from gib.runtime.world import SensorGeometry, World

        class View(SensorGeometry, World):
            pass

        return View(folder, device="cpu", ground_color=0.94)

    def public_state(self, state):
        return {k: state[k] for k in ("joints", "xyz", "quat_wxyz", "width", "yaw_deg") if k in state}
