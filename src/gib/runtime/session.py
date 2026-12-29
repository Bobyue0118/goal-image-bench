"""Single owner of Newton advancement for live, reference and frozen sessions."""

import numpy as np

from .checkpoint import Checkpoint, NewtonState
from .dynamics import ContactOverflow
from .safety import Safety


def serial_reason(device, task, live):
    if live is None:
        return "frozen_decisions"
    if live.lookahead is False:
        return "disabled"
    if not device.rewindable:
        return "controller"
    if task.branch is not None:
        if not task.branch.get("rewindable"):
            if live.lookahead:
                raise ValueError("--lookahead requires a task patch with simulator.rewindable=true")
            return "patch_without_restore"
        if not live.lookahead:
            return "patch_default_serial"
    return None


class Runtime:
    def __init__(self, controller, *, rewindable, patched=False):
        self.controller = c = controller
        self.sim = c.sim
        self.lock = c.lock
        self.validate_state()
        self.safety = Safety(c)
        self.owner = object()
        self.newton = NewtonState(c.sim, patched=patched) if rewindable else None
        if patched and rewindable:
            self.verify_patch()

    def validate_state(self):
        sim = self.sim
        if not np.isfinite(sim.a.joint_q.numpy()).all() or (
            sim.a.particle_q is not None and not np.isfinite(sim.a.particle_q.numpy()).all()
        ):
            raise FloatingPointError(f"Non-finite Newton state at tick {self.tick}")

    def verify_patch(self):
        # Verify at tick zero, before launching a model or publishing an observation.
        start = self.checkpoint()
        for i in range(2):
            if not self.advance(tentative=True):
                raise ValueError("Cannot verify patched solver during an initial collision")
            state = self.newton.capture()
            extra = state.pop("extra")
            if i == 0:
                baseline, expected = state, extra
            elif (
                extra.keys() != expected.keys()
                or any(not np.array_equal(expected[k], a) for k, a in extra.items())
                or any(not np.array_equal(baseline[k], a) for k, a in state.items())
            ):
                raise RuntimeError("Non-deterministic patch after idle restore")
            self.restore(start)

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
        self.validate_state()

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
            try:
                self.sim.step()
            except ContactOverflow:
                if not tentative:
                    raise
                # Roll back the private tick. Reaching it on the committed path still fails.
                return False
            if not s.sample(phase, tentative):
                return False
        c.tick += 1
        self.validate_state()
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
