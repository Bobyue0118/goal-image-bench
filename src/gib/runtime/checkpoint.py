"""Idle controller snapshots for speculative execution."""

import mujoco
import numpy as np

INTEGRATION = mujoco.mjtState.mjSTATE_INTEGRATION


class RecordEndpoint:
    """Send the exact scored state over the existing private physics pipe."""

    def __init__(self, *args, endpoint=None):
        super().__init__(*args)
        self.prior_ticks = 0
        self.sent_path = None
        self.initial_contacts = None
        if endpoint is not None:
            self.restore(*endpoint)

    def snapshot(self):
        row = super().snapshot()
        mj = np.empty(mujoco.mj_stateSize(self.model, INTEGRATION))
        mujoco.mj_getState(self.model, self.data, mj, INTEGRATION)
        ticks = self.prior_ticks + self.tick
        arrays = dict(
            integration=mj, drive=self.sim.q.copy(), velocity=self.sim.qd.copy(), target=self.target.copy()
        )
        for name in ("joint_q", "joint_qd", "body_q", "body_qd"):
            arrays[name] = getattr(self.sim.a, name).numpy().copy()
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
            job=job,
            contacts=[state["left_contact"], state["right_contact"]],
        )
        row["endpoint"] = meta, arrays
        return row

    def restore(self, meta, arrays):
        mujoco.mj_setState(self.model, self.data, arrays["integration"], INTEGRATION)
        for name in ("joint_q", "joint_qd", "body_q", "body_qd"):
            getattr(self.sim.a, name).assign(arrays[name])
        self.sim.q[:] = arrays["drive"]
        self.sim.qd[:] = arrays["velocity"]
        self.target[:] = arrays["target"]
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
