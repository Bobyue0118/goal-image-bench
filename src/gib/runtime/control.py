"""Controller contract. Only Runtime can integrate or advance the clock."""

import threading
from abc import ABC, abstractmethod

import mujoco
import numpy as np
from simple_rua.environment import Event


class MotionController(ABC):
    def initialize(self, output, stop, wrists, arm_indices):
        self.output, self.stop = output, stop
        self.lock = threading.Condition()
        self.call = self.job = None
        self.tick = self.step = 0
        self.target = self.sim.q[: len(self.sim.world.meta["home"])].copy()
        self.arm_indices = np.array(arm_indices)
        self.wrists = tuple(wrists)
        self.sensors = np.array(list(wrists.values()), dtype=int)
        if not self.wrists or min(self.sensors) <= 0 or len(set(self.sensors)) != len(self.wrists):
            raise ValueError("Every arm needs a distinct wrist sensor")
        self.weight = self.model.body_subtreemass[self.sensors, None] * self.model.opt.gravity
        self.next_velocity = None

    def mark(self, kind, **data):
        if self.call is not None:
            data["call"] = self.call
        self.output.send(Event(kind, self.tick, data))

    @property
    def joints(self):
        return self.sim.a.joint_q.numpy()[: len(self.target)]

    def arm_positions(self):
        return self.joints[self.arm_indices]

    def wrist_forces(self):
        # World-aligned internal reaction at each incoming wrist joint.
        mujoco.mj_rnePostConstraint(self.model, self.data)
        load = self.data.cfrc_int[self.sensors, 3:] + self.weight
        return np.linalg.norm(load, axis=1)

    def drive(self, phase):
        q = self.sim.q[: len(self.target)]
        if phase == 0:
            q[:] = 0.5 * (q + self.target)
        else:
            q[:] = self.target
            if self.next_velocity is not None:
                self.sim.qd[self.arm_indices] = self.next_velocity
                self.next_velocity = None

    def interrupt(self):
        # Hold measured fingers as well as arms. Never teleport actual joints.
        self.target[:] = self.joints
        self.sim.q[: len(self.target)] = self.target
        self.sim.qd[: len(self.target)] = 0
        self.next_velocity = None

    def retreat_command(self, position, velocity):
        self.target[self.arm_indices] = position
        if velocity is not None:
            self.sim.qd[self.arm_indices], self.next_velocity = velocity

    def refresh(self):
        """Refresh derived measurements when a station caches live array views."""

    def save_state(self):
        if self.job is not None or self.next_velocity is not None:
            raise ValueError("Controller is not at an idle boundary")
        return self.target.copy()

    def restore_state(self, state):
        self.target[:] = state
        self.next_velocity = None
        self.refresh()

    @abstractmethod
    def submit(self, tool, args): ...

    @abstractmethod
    def validate_actions(self, actions): ...

    @abstractmethod
    def prepare_motion(self, elapsed): ...

    @abstractmethod
    def finish_motion(self, elapsed): ...

    @abstractmethod
    def measure(self): ...

    @abstractmethod
    def plan_retreat(self, history): ...
