"""Panda planning and motion completion. The episode owns time and protection."""
import time

import numpy as np

from simple_rua.environment import MotionResult

from .motion import TOPDOWN_DEG, tilt_deg
from .robot import GRIPPERS, HOME, PHYSICS_HZ

FINGER_SPEED = .2


class PandaMotion:
    def measure(self):
        pose, q = self.tcp.entity_pose, self.arm.qpos
        touching = self.touching()
        state = dict(xyz=(pose.p - self.origin).round(5).tolist(),
                     quat_wxyz=pose.q.astype(float).round(7).tolist(),
                     joints=q[:7].astype(float).round(7).tolist(),
                     width=round(float(q[7:].sum()), 5),
                     left_contact="panda_leftfinger" in touching,
                     right_contact="panda_rightfinger" in touching)
        if tilt_deg(pose) <= TOPDOWN_DEG:
            axis = pose.to_transformation_matrix()[:2, 0]
            state["yaw_deg"] = round(float(np.degrees(np.arctan2(axis[1], axis[0]))), 2)
        return state

    def solve_ik(self, x, y, z, yaw=None, quat_wxyz=None, arm=None):
        if arm is not None:
            raise ValueError("An arm selector requires a dual-arm robot")
        if (yaw is None) == (quat_wxyz is None) or (quat_wxyz is not None and len(quat_wxyz) != 4):
            raise ValueError("Provide either yaw or a four-component quat_wxyz")
        goal = self.planner.tcp_goal([x, y, z, yaw] if yaw is not None else [x, y, z, *quat_wxyz])
        with self.lock:
            current, base = self.arm.qpos.copy(), self.arm.pose
        seed = HOME.copy()
        seed[7:] = current[7:]
        seed[0] = np.arctan2(x - base.p[0], base.p[1] - y)
        if yaw is not None:
            seed[6] = (seed[0] - np.pi/4 - np.deg2rad(yaw) + np.pi) % (2*np.pi) - np.pi
        for initial in (current, seed):
            q = self.planner.pose_ik(base.inv() * goal, initial)
            if q is not None:
                return {"joints": q[:7].round(7).tolist()}
        raise ValueError("No valid IK for the requested pose. Try a different orientation or position.")

    def plan(self, tool, args, current, pose, base):
        if tool == "gripper":
            width = args["width"]
            if not 0 <= width <= GRIPPERS[self.gripper]:
                raise ValueError(f"Expected a gap in [0, {GRIPPERS[self.gripper]}] m for {self.gripper}")
            points = [[width]]
            delta = width / 2 - current[7:]
            n = max(100, int(np.ceil(1.5 * np.max(np.abs(delta)) * PHYSICS_HZ / FINGER_SPEED)))
            t = np.arange(1, n+1)[:, None] / n
            path = current[7:] + delta * t*t*(3-2*t)
            return points, path, [len(path)]
        points = args["points"]
        path, ends = self.planner.plan(tool, points, current, pose, base)
        return points, path, ends

    def validate_actions(self, actions):
        # Predict each endpoint without touching the live robot. drive() replans
        # from measurements because contacts can change the actual endpoint.
        with self.lock:
            q, pose, base = self.arm.qpos.copy(), self.tcp.entity_pose, self.arm.pose
        seconds = 0.
        for index, action in enumerate(actions, 1):
            tool = action["tool"]
            try:
                _, path, _ = self.plan(tool, action, q, pose, base)
            except ValueError as exc:
                raise ValueError(f"Action {index} ({tool}) rejected before execution. {exc}") from exc
            seconds += (len(path) + 75) / PHYSICS_HZ
            if seconds >= 89:
                raise ValueError("Sequence exceeds the 90 s tool timeout. Split the actions.")
            if tool == "gripper":
                q[7:] = path[-1]
            else:
                q[:7] = path[-1]
                self.planner.model.compute_forward_kinematics(q)
                pose = base * self.planner.model.get_link_pose(self.planner.tip)

    def planning_state(self):
        with self.lock:
            if self.job is not None:
                raise RuntimeError("Motion already in progress")
            return self.tick, self.arm.qpos.copy(), self.tcp.entity_pose, self.arm.pose

    def submit(self, tool, args, *, snapshot=None):
        """Use the planning snapshot, then install the motion on the current tick."""
        plan_tick, current, pose, base = self.planning_state() if snapshot is None else snapshot
        begin = time.monotonic_ns()
        points, path, ends = self.plan(tool, args, current, pose, base)
        if tool == "gripper":
            velocity = np.zeros_like(path)
        else:
            velocity = self.arm_velocity_targets(path, ends, current)
        planned = time.monotonic_ns()
        plan_ms = (planned - begin) / 1e6
        if len(path) / PHYSICS_HZ >= 89:
            raise ValueError("Trajectory exceeds the 90 s tool timeout. Split the waypoint list.")
        with self.lock:
            if self.stop.is_set():
                raise RuntimeError("Physics clock stopped")
            if tool == "move_xyzyaw" and tilt_deg(self.tcp.entity_pose) > TOPDOWN_DEG:
                raise ValueError("TCP left the top-down range during planning. No motion submitted.")
            if np.max(np.abs(self.arm.qpos[:7] - current[:7])) > .01:
                raise RuntimeError("Arm moved during planning. Check the state and retry.")
            self.step += 1
            self.job = req = dict(start=self.tick, path=path, velocity=velocity, ends=ends,
                                  index=0, tool=tool)
            self.mark("motion.begin", step=self.step, tool=tool, points=points, end_offsets=ends,
                      plan_ms=round(plan_ms, 4), plan_tick=plan_tick, plan_start_ns=begin, plan_end_ns=planned)
            return req

    def waypoint(self, elapsed):
        job, arm = self.job, self.arm
        i = job["index"]
        end = job["ends"][i]
        final = i + 1 == len(job["ends"])
        gripping = job["tool"] == "gripper"
        error = 0 if gripping else np.max(np.abs(arm.qpos[:7] - job["path"][end-1]))
        if final and elapsed-end < 75:
            if gripping or error > .01 or np.max(np.abs(arm.qvel[:7])) > .04:
                return
        motion = "completed" if error <= .06 else "stalled"
        waypoint = i+1
        measured = self.measure()
        self.mark("motion.waypoint", step=self.step, index=waypoint, measured=measured, motion=motion)
        if motion == "stalled":
            self.targets(False, arm.qpos[:7], np.zeros(7))
        elif not final:
            job["index"] += 1
            return
        job["result"] = MotionResult(self.step, self.tick, motion, waypoint, job.get("detail", ""))
        self.mark("motion.end", step=self.step, motion=motion, measured=measured)
        self.job = None
