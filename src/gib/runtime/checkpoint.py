"""Private idle snapshots. Reconstruct derived contact state without charging a tick."""

from copy import copy, deepcopy
from dataclasses import dataclass
from typing import Protocol

import mujoco
import numpy as np
import warp as wp

INTEGRATION = mujoco.mjtState.mjSTATE_INTEGRATION


class Rewindable(Protocol):
    def save_state(self): ...
    def restore_state(self, state): ...


@dataclass(frozen=True)
class Checkpoint:
    owner: object
    tick: int
    step: int
    physics: tuple
    controller: object
    safety: tuple


class NewtonState:
    """Actual arrays may swap at each solve. Resolve their current owners on every use."""

    def __init__(self, sim):
        self.sim = sim
        self.model, self.data = sim.solver.mj_model, sim.solver.mj_data
        self.extra = sim.solver if sim.world.cords and hasattr(sim.solver, "save_state") else None
        self.before = self.initial = None

    def buffers(self):
        for prefix, obj in (("", self.sim.a), ("control.", self.sim.control)):
            for name, value in vars(obj).items():
                if isinstance(value, wp.array):
                    yield prefix + name, value.numpy()
        for name in ("body_f", "particle_f"):
            force = getattr(self.sim.b, name)
            if force is not None:
                yield "scratch." + name, force.numpy()

    def capture(self):
        arrays = {k: v.copy() for k, v in self.buffers()}
        mj = np.empty(mujoco.mj_stateSize(self.model, INTEGRATION))
        mujoco.mj_getState(self.model, self.data, mj, INTEGRATION)
        arrays["integration"] = mj
        if self.extra is not None:
            arrays["extra"] = deepcopy(self.extra.save_state())
        return arrays

    def apply(self, arrays):
        mujoco.mj_setState(self.model, self.data, arrays["integration"], INTEGRATION)
        for name, dst in self.buffers():
            dst[:] = arrays[name]
        if self.extra is not None:
            self.extra.restore_state(deepcopy(arrays["extra"]))

    def save_state(self):
        if self.before is None and self.initial is None:
            self.initial = copy(self.data)
        return self.capture(), self.before, self.data.ncon

    def restore_state(self, state):
        arrays, before, ncon = state
        expected = dict(self.buffers(), integration=np.empty(mujoco.mj_stateSize(self.model, INTEGRATION)))
        for src in (arrays, before) if before is not None else (arrays,):
            for name, dst in expected.items():
                if name not in src or src[name].shape != dst.shape or src[name].dtype != dst.dtype:
                    raise ValueError(f"Invalid Newton checkpoint field {name}")
        if before is None:
            mujoco.mj_copyData(self.data, self.model, self.initial)
        else:
            self.apply(before)
            record = self.sim.record_substep
            try:
                self.sim.record_substep = None
                self.sim.step()
            finally:
                self.sim.record_substep = record
            for name, value in self.buffers():
                if name.endswith(("_q", "_qd")) and not np.array_equal(value, arrays[name]):
                    raise RuntimeError(f"Newton replay diverged at {name}")
        if self.data.ncon != ncon:
            raise RuntimeError("Contact count changed during Newton replay")
        self.before = before
        self.apply(arrays)
        mujoco.mj_rnePostConstraint(self.model, self.data)
