"""Shared live, replay and reference physics. No author scoring runs in the controller."""

import json
from contextlib import contextmanager

import mujoco
import numpy as np
import warp as wp
from simple_rua.environment import Evaluation, TaskSpec
from simple_rua.recording.driver import TargetDriver
from simple_rua_envs import yam as arm
from simple_rua_envs.panda.robot import DEFAULT_GRIPPER
from yam_arena import constants as c

from gib.registry.evidence import RENDERER
from gib.runtime import controller, yam
from gib.stations.camera import ASSETS, TABLE_Z
from gib.validation.views import compare


def robot_spec(p):
    w = p.sensor.world
    if p.task.station == "franka":
        robot = json.loads((ASSETS / "rig.json").read_text())["robot"]
    else:
        robot = dict(
            robot="Dual I2RT YAM",
            description="Table centre, metres, x right, y away and z up. move_j takes synchronized "
            "left q1..6, opening, right q1..6, opening. Radians, opening 0 closed to 1 fully open. "
            "solve_ik requires arm left or right. External camera above two unmodified wrist feeds. "
            "No automatic collision avoidance.",
            bases={s: (v - [0, 0, TABLE_Z]).tolist() for s, v in w.bases.items()},
            joint_limits=arm.LIMITS.tolist(),
            max_gap_m=arm.OPEN,
            tcp_offset_m=c.TCP_OFFSET,
            pad_tip_past_tcp_m=c.PAD_TIP_PAST_TCP,
            table=dict(size_xy_m=[1.2, 0.7]),
        )
    robot["camera"] = p.cameras["initial"]
    robot["goal_cameras"] = [p.cameras[k] for k in p.task.goals]
    return robot


class Episode:
    def __init__(self, prepared, trace):
        self.p = prepared
        self.trace = trace
        t = prepared.task
        self.yam = t.station == "dual_yam"
        note = (
            f"Reproduce the physical result specified by the {len(t.goals)} goal image(s). "
            "The last attachment shows the initial scene. Use the supplied robot tools. "
            f"You have {t.time_limit_s} seconds of evaluation time, including thinking and motion. "
            f"The total offline script budget is {t.budget_ns / 1e9:g} seconds (2% of the limit). "
            "Each goal has its own external calibration in goal_cameras, in attachment order. "
            "The camera module uses the live external calibration only. All scripts, including failed ones, "
            "count toward the budget. Exceeding the budget invalidates the episode. "
            "Release the objects and leave the result stable. Use clock() for evaluation time."
        )
        meta = dict(
            host_timing=2,
            physics_hz=250,
            camera_hz=30,
            simulator="newton",
            renderer=RENDERER,
            deployment="gib.deployment.v1",
            time_limit_s=t.time_limit_s,
            other_goals=[f"../obs/goal_{i}.png" for i in range(2, len(t.goals) + 1)],
        )
        tools = dict(tools=("move_j", "solve_ik")) if self.yam else {}
        self.spec = TaskSpec(
            t.id,
            note,
            robot_spec(prepared),
            prepared.images["initial"],
            30,
            prepared.images[t.goals[0]],
            metadata=meta,
            **tools,
        )

    def public_state(self, state):
        keys = (
            ("joint_pos", "left", "right") if self.yam else ("joints", "xyz", "quat_wxyz", "width", "yaw_deg")
        )
        return {k: state[k] for k in keys if k in state}

    def reset_render_history(self):
        self.p.sensor.reset_history()

    def render_sample(self, row):
        world = self.p.sensor.world
        world.place(row["q"], row["poses"])
        return self.p.sensor.rgb(self.p.cameras["initial"], settle=row["tick"] == 0)

    def evaluate(self, row, seconds):
        frame = dict(
            tick=row["tick"],
            seconds=seconds,
            step=row["step"],
            moving=row["moving"],
            state=row["state"],
            poses=row["public_poses"],
            contacts=row["contacts"],
        )
        self.trace.write(json.dumps(frame, separators=(",", ":"), allow_nan=False) + "\n")
        return Evaluation(terminated=seconds >= self.p.task.time_limit_s)


class Driver(TargetDriver):
    def __init__(self, env, source, *, lookahead=False):
        # Warm RTX temporal filters with the last seven valid camera poses after a cut.
        super().__init__(env, source, lookahead=lookahead, render_history=7)

    @contextmanager
    def open_controller(self, stop):
        with wp.ScopedDevice("cpu"):
            folder = self.env.p.folder
            if self.env.yam:
                p = yam.YamController(yam.load(folder), "yam", self, None, stop)
            else:
                p = controller.Controller(controller.load(folder), DEFAULT_GRIPPER, self, None, stop)
        yield p

    def after_tick(self):
        sim = self.physics.sim
        if not np.isfinite(sim.a.joint_q.numpy()).all() or (
            sim.world.cords and not np.isfinite(sim.a.particle_q.numpy()).all()
        ):
            raise FloatingPointError(f"Non-finite Newton state at tick {self.physics.tick}")

    def snapshot(self, target_ns, steps):
        exposure = super().snapshot(target_ns, steps)
        row = exposure.row
        p = self.physics
        poses = {k: np.asarray(v)[[0, 1, 2, 4, 5, 6, 3]] for k, v in row["poses"].items()}
        poses.update(p.sim.world.nodes(p.sim.a))
        row["poses"] = poses
        row["public_poses"] = {}
        for k, pose in poses.items():
            a = np.array(pose, dtype=float)
            a[..., 2] -= TABLE_Z
            row["public_poses"][k] = a.tolist()
        if not row["tick"]:
            if not np.allclose(row["q"], self.env.p.sensor.world.meta["home"], atol=1e-6, rtol=0):
                raise ValueError("Robot differs from the station home configuration")
            for k, pose in self.env.p.layouts["initial"].items():
                if not np.allclose(poses[k], pose, atol=1e-6, rtol=0):
                    raise ValueError(f"{k} differs from the declared initial state")
        contacts = []
        wrench = np.empty(6)
        for i, contact in enumerate(p.data.contact):
            if contact.dist > 0:
                continue
            mujoco.mj_contactForce(p.model, p.data, i, wrench)
            names = [
                p.model.body(int(p.model.geom_bodyid[g])).name
                if g >= 0
                else mujoco.mj_id2name(p.model, mujoco.mjtObj.mjOBJ_FLEX, int(f))
                for g, f in zip(contact.geom, contact.flex, strict=True)
            ]
            contacts.append(
                dict(
                    bodies=names,
                    normal_N=float(wrench[0]),
                    distance_m=float(contact.dist),
                    xyz=(contact.pos - [0.0, 0.0, TABLE_Z]).tolist(),
                )
            )
        row["contacts"] = contacts
        return exposure

    def evaluate(self, exposure, terminal=False):
        if self.frame == 0:
            from pathlib import Path

            from PIL import Image

            from gib.registry import write_json

            folder = Path(self.env.trace.name).parent
            report = compare(self.spec.start, exposure.rgb, rtx=True)
            write_json(folder / "initial_diff.json", report)
            if not report["match"]:
                Image.fromarray(exposure.rgb).save(folder / "actual_initial.png")
                raise ValueError("Actual Newton frame zero differs from submitted initial image")
        return super().evaluate(exposure, terminal)
