"""Single owner of Newton advancement for live, reference and frozen sessions."""

import numpy as np

from .checkpoint import Checkpoint, NewtonState
from .safety import Safety


class Runtime:
    def __init__(self, controller, *, rewindable):
        self.controller = c = controller
        self.sim = c.sim
        self.lock = c.lock
        self.safety = Safety(c)
        self.owner = object()
        self.newton = NewtonState(c.sim) if rewindable else None

    @property
    def tick(self):
        return self.controller.tick

    @property
    def step(self):
        return self.controller.step

    def is_idle(self):
        return self.controller.job is None and not self.safety.active

    def checkpoint(self):
        if self.newton is None or not self.is_idle():
            raise ValueError("Expected a rewindable, idle runtime")
        return Checkpoint(
            self.owner,
            self.tick,
            self.step,
            self.newton.save_state(),
            self.controller.save_state(),
            self.safety.save_state(),
        )

    def restore(self, point):
        if point.owner is not self.owner or not self.is_idle() or point.step != self.step:
            raise ValueError("Only idle checkpoints of the same episode and action may be restored")
        self.newton.restore_state(point.physics)
        self.controller.restore_state(point.controller)
        self.safety.restore_state(point.safety)
        self.controller.tick = point.tick

    def validate_actions(self, actions):
        self.controller.validate_actions(actions)

    def query(self, tool, args):
        return getattr(self.controller, tool)(**args)

    def measure(self):
        state = self.controller.measure()
        if self.safety.last:
            state["safety"] = self.safety.last
        return state

    def submit(self, tool, args):
        if self.safety.active or self.safety.latched:
            raise ValueError("Whole robot under wrist protection. Observe before retrying.")
        return self.controller.submit(tool, args)

    def advance(self, *, tentative=False):
        c = self.controller
        s = self.safety
        if tentative and not self.is_idle():
            raise RuntimeError("Speculation requires idle control")
        elapsed = c.tick + 1 - c.job["start"] if c.job else None
        if s.active:
            s.prepare()
        elif c.job:
            c.prepare_motion(elapsed)
        for phase in (0, 1):
            c.drive(phase)
            if phase and self.newton:
                self.newton.before = self.newton.capture()
            self.sim.step()
            if not s.sample(phase, tentative):
                return False
        c.tick += 1
        c.refresh()
        if s.active:
            s.finish()
        elif c.job:
            c.finish_motion(elapsed)
        return True

    def snapshot(self):
        c = self.controller
        q = self.sim.snapshot()
        if not np.isfinite(q).all():
            raise FloatingPointError(f"Non-finite Newton state at tick {self.tick}")
        n = len(c.target)
        poses = dict(zip(self.sim.world.slots, q[n:].reshape(-1, 7), strict=True))
        poses.update(self.sim.world.nodes(self.sim.a))
        return dict(
            tick=self.tick,
            step=self.step,
            q=q[:n],
            state=self.measure(),
            moving=not self.is_idle(),
            poses=poses,
            contacts=self.sim.contacts(),
        )
