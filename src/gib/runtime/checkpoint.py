"""Idle controller snapshots for speculative execution."""

from copy import copy

import mujoco
import numpy as np
import warp as wp

INTEGRATION = mujoco.mjtState.mjSTATE_INTEGRATION


class RecordEndpoint:
    """Send the exact scored state over the existing private physics pipe."""

    def __init__(self, *args, endpoint=None):
        super().__init__(*args)
        self.prior_ticks = 0
        self.sent_path = None
        self.initial_contacts = None
        self._initial_data = None
        self._before_solve = None
        if endpoint is not None:
            self.restore(*endpoint)

    def _buffers(self):
        # Include all allocated Newton state and control arrays, including applied
        # forces. The scratch state can also supply forces after the next swap.
        sim = self.sim
        for prefix, obj in (("", sim.a), ("control.", sim.control)):
            for name, value in vars(obj).items():
                if isinstance(value, wp.array):
                    yield prefix + name, value.numpy()
        for name in ("body_f", "particle_f"):
            force = getattr(sim.b, name)
            if force is not None:
                yield "scratch." + name, force.numpy()

    def _capture(self):
        arrays = {k: v.copy() for k, v in self._buffers()}
        mj = np.empty(mujoco.mj_stateSize(self.model, INTEGRATION))
        mujoco.mj_getState(self.model, self.data, mj, INTEGRATION)
        return dict(arrays, integration=mj, target=self.target.copy())

    def _apply(self, arrays):
        mujoco.mj_setState(self.model, self.data, arrays["integration"], INTEGRATION)
        for name, dst in self._buffers():
            dst[:] = arrays[name]
        self.target[:] = arrays["target"]

    def snapshot(self):
        row = super().snapshot()
        ticks = self.prior_ticks + self.tick
        arrays = self._capture()
        if self._before_solve is not None:
            arrays.update(("before." + k, v) for k, v in self._before_solve.items())
        elif self._initial_data is None:
            self._initial_data = copy(self.data)
        job = None
        if self.job:
            job = {k: v for k, v in self.job.items() if k not in ("path", "velocity")}
            job["start"] -= self.tick
            # A path can span thousands of ticks. Transfer it once per motion or retreat.
            if self.job["path"] is not self.sent_path:
                self.sent_path = self.job["path"]
                arrays["path"] = self.sent_path
                if "velocity" in self.job:
                    arrays["path_velocity"] = self.job["velocity"]
        state = row["state"]
        meta = dict(
            tick=self.tick,
            total_ticks=ticks,
            step=self.step,
            contact_count=self.data.ncon,
            job=job,
            contacts=[state["left_contact"], state["right_contact"]],
        )
        row["endpoint"] = meta, arrays
        return row

    def restore(self, meta, arrays):
        self._apply(arrays)
        self.prior_ticks = meta["total_ticks"]
        self.contact_tick = self.tick
        self.initial_contacts = {
            name
            for name, on in zip(dict.fromkeys(self.fingers.values()), meta["contacts"], strict=True)
            if on
        }
        if meta["job"]:
            self.job = dict(meta["job"], path=arrays["path"])
            if "path_velocity" in arrays:
                self.job["velocity"] = arrays["path_velocity"]
            self.mark("motion.begin", step=self.step, tool=self.job["tool"], resumed=True)

    def _rewind_idle(self, meta, arrays):
        # Contact forces and solver-derived data reflect the final substep.
        # Replay just that solve, without recording another tick or camera frame.
        before = {k[7:]: v for k, v in arrays.items() if k.startswith("before.")}
        expected = dict(
            self._buffers(), target=self.target, integration=np.empty(mujoco.mj_stateSize(self.model, INTEGRATION))
        )
        for state in (arrays, before) if meta["tick"] else (arrays,):
            for name, dst in expected.items():
                if name not in state or state[name].shape != dst.shape or state[name].dtype != dst.dtype:
                    raise ValueError(f"Invalid Newton checkpoint field {name}")
        if meta["tick"]:
            self._apply(before)
            record = self.sim.record_substep
            try:
                self.sim.record_substep = None
                self.sim.step()
            finally:
                self.sim.record_substep = record
            for name, value in self._buffers():
                if name.endswith(("_q", "_qd")) and not np.array_equal(value, arrays[name]):
                    raise RuntimeError(f"Newton replay diverged at {name}")
        else:
            mujoco.mj_copyData(self.data, self.model, self._initial_data)
        if self.data.ncon != meta["contact_count"]:
            raise RuntimeError("Contact count changed during Newton replay")
        self._before_solve = before or None
        self.tick, self.step = meta["tick"], meta["step"]
        self.restore(meta, arrays)
        self.prior_ticks -= self.tick
        self.sent_path = None

    def touching(self):
        # Contact forces are derived data from the previous substep, absent in mj_setState.
        if self.initial_contacts is not None and self.tick == self.contact_tick:
            return self.initial_contacts
        return super().touching()

    def mark(self, event, **data):
        if event == "motion.backtrack" and self.prior_ticks:
            data["source_tick"] = max(-self.prior_ticks, self.tick - len(self.history))
        # The old command has no tool call in the new agent session.
        if self.step == 0 and event.startswith("motion."):
            event = "continuation." + event
        return super().mark(event, **data)
