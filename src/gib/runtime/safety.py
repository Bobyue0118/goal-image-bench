"""Mandatory, whole-robot protection. All times below are 2 ms drive intervals."""

from collections import deque
from copy import deepcopy

import numpy as np
from simple_rua.environment import MotionResult

LIMIT_N = 50.0
HISTORY_MS = 100
DRIVE_MS = 2
# Reject sustained overload during a retreat, allowing the initial impact to decay.
OVERLOAD_SAMPLES = 10
SETTLE_TICKS = 125
POSITION_TOLERANCE = 0.06
POLICY = dict(
    limit_n=LIMIT_N,
    history_ms=HISTORY_MS,
    sample_ms=DRIVE_MS,
    overload_samples=OVERLOAD_SAMPLES,
    settle_ticks=SETTLE_TICKS,
    tolerance_rad=POSITION_TOLERANCE,
    scope="whole_embodiment",
    gripper="hold_measured",
)


class Safety:
    def __init__(self, controller):
        self.c = controller
        self.history = deque([controller.arm_positions()], maxlen=HISTORY_MS // DRIVE_MS + 1)
        self.active = self.latched = False
        self.last = None
        self.path = None
        self.overload = 0

    def save_state(self):
        if self.active:
            raise ValueError("Cannot checkpoint during retreat")
        return np.stack(self.history), self.latched, deepcopy(self.last)

    def restore_state(self, state):
        history, self.latched, last = state
        self.last = deepcopy(last)
        self.history.clear()
        self.history.extend(history.copy())
        self.overload = 0

    def sample(self, phase, tentative):
        c = self.c
        forces = c.wrist_forces()
        if forces.shape != (len(c.wrists),) or not np.isfinite(forces).all():
            raise FloatingPointError("Invalid wrist measurements")
        self.history.append(c.arm_positions())
        hit = np.flatnonzero(forces >= LIMIT_N)
        if self.active:
            self.latched = bool(hit.size)
            self.overload = self.overload + 1 if hit.size else 0
            if self.overload >= OVERLOAD_SAMPLES and not self.blocked:
                self.blocked = True
                c.interrupt()
            return True
        if not hit.size:
            self.latched = False
            return True
        if self.latched:
            return True
        if tentative:
            # The scheduler discards this incomplete cycle. No speculative event is sent.
            return False

        stamp = (2 * c.tick + phase + 1) * DRIVE_MS
        self.active = self.latched = True
        self.overload = 0
        self.blocked = False
        self.knots = np.stack(list(reversed(self.history)))
        self.last = dict(
            at_ms=stamp,
            source_ms=stamp - (len(self.knots) - 1) * DRIVE_MS,
            arms=[c.wrists[i] for i in hit],
            forces_n=dict(zip(c.wrists, forces.tolist(), strict=True)),
            status="retreating",
            step=c.step if c.job else None,
        )
        c.interrupt()
        c.mark("safety.trigger", **self.last, target=self.knots[-1].tolist())
        return True

    def prepare(self):
        if self.pos < len(self.path):
            v = None if self.velocities is None else self.velocities[self.pos]
            self.c.retreat_command(self.path[self.pos], v)
        else:
            self.c.sim.qd[self.c.arm_indices] = 0

    def finish(self):
        c = self.c
        if self.path is None:
            # An impact on the first half-step has already cancelled the pending drive.
            self.knots[0] = c.arm_positions()
            try:
                self.path, self.velocities = c.plan_retreat(self.knots)
            except ValueError as exc:
                self.last = dict(self.last, reason=str(exc))
                self.blocked = True
            self.pos = 0
            if not self.blocked:
                return
        else:
            self.pos += 1
            if not self.blocked and self.pos < len(self.path):
                return
            if not self.blocked:
                c.sim.qd[c.arm_indices] = 0
                error = np.max(np.abs(c.arm_positions() - self.path[-1]))
                if self.latched or error > POSITION_TOLERANCE:
                    if self.pos < len(self.path) + SETTLE_TICKS:
                        return
                    self.blocked = True
        if self.blocked:
            c.interrupt()
        status = "blocked" if self.blocked else "retreated"
        self.active = False
        self.path = None
        self.last = dict(self.last, status=status, end_ms=c.tick * 2 * DRIVE_MS)
        c.mark("safety.end", **self.last)
        if c.job is not None:
            arm = ", ".join(self.last["arms"])
            force = max(self.last["forces_n"].values())
            detail = f"Wrist limit {LIMIT_N:g} N on {arm} ({force:.2f} N). Whole robot {status}."
            c.job["result"] = MotionResult(c.step, c.tick, "interrupted", c.job["index"] + 1, detail)
            c.job = None
            c.mark("motion.end", step=c.step, motion="interrupted", measured=c.measure())
