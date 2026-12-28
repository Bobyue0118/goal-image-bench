"""CPU Newton regression tests for both physical embodiments and their common clock."""

import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import warp as wp

from gib.embodiments import OFFICIAL, resolve
from gib.runtime.build import compile_scene
from gib.runtime.session import Runtime
from gib.sdk import Scene


class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.enterClassContext(wp.ScopedDevice("cpu"))
        for name in OFFICIAL:
            compile_scene(cls.root / name, name, {"initial": Scene()})

    def robot(self, name):
        self.events = []
        c = resolve(name).create_controller(
            self.root / name, SimpleNamespace(send=self.events.append), threading.Event()
        )
        return Runtime(c, rewindable=True)

    def test_independent_loads(self):
        for name in OFFICIAL:
            r = self.robot(name)
            c = r.controller
            for _ in range(30):
                r.advance()
            np.testing.assert_allclose(c.wrist_forces(), 0, atol=0.001)
            cp = r.checkpoint()
            for i, wrist in enumerate(c.wrists):
                link = "panda_hand" if name == "franka" else wrist + "/gripper"
                j = r.sim.world.links[link]
                for axis in range(3):
                    r.restore(cp)
                    for _ in range(120):
                        for state in (r.sim.a, r.sim.b):
                            state.body_f.numpy()[j, axis] = 10
                        r.advance()
                    np.testing.assert_allclose(c.wrist_forces(), np.eye(len(c.wrists))[i] * 10, atol=0.03)
            self.assertEqual(self.events, [])

    def test_physical_overload(self):
        for name in OFFICIAL:
            with self.subTest(station=name):
                r = self.robot(name)
                for _ in range(30):
                    r.advance()
                link = "panda_hand" if name == "franka" else "right/gripper"
                j = r.sim.world.links[link]
                for _ in range(24):
                    for buf in (r.sim.a, r.sim.b):
                        buf.body_f.numpy()[j, 2] = -85
                    r.advance()
                    if r.safety.active:
                        break
                self.assertTrue(r.safety.active)
                for buf in (r.sim.a, r.sim.b):
                    buf.body_f.numpy()[j, 2] = 0
                for _ in range(1200):
                    r.advance()
                    if r.is_idle():
                        break
                self.assertTrue(r.is_idle())
                arm = "arm" if name == "franka" else "right"
                self.assertEqual(r.safety.last["arms"], [arm])
                self.assertGreaterEqual(r.safety.last["forces_n"][arm], 50.0)
                self.assertEqual(r.safety.last["status"], "retreated")

    def test_restore_before_wrist_limit(self):
        for name in OFFICIAL:
            r = self.robot(name)
            c = r.controller
            for _ in range(30):
                r.advance()
            cp = r.checkpoint()
            for _ in range(125):
                r.advance(tentative=True)
            for _ in range(2):
                r.restore(cp)
                with patch.object(c, "wrist_forces", return_value=np.full(len(c.wrists), 50.0)):
                    self.assertFalse(r.advance(tentative=True))
                self.assertEqual(self.events, [])
                self.assertTrue(r.is_idle())
            r.restore(cp)
            np.testing.assert_array_equal(r.safety.save_state()[0], cp.safety[0])

    def test_whole_robot_and_interruption(self):
        for name, phase, trigger in [
            ("franka", 1, [50.0]),
            ("dual_yam", 0, [50.0, 0.0]),
            ("dual_yam", 1, [0.0, 51.0]),
            ("dual_yam", 0, [60.0, 60.0]),
        ]:
            with self.subTest(name=name, phase=phase, forces=trigger):
                r = self.robot(name)
                c = r.controller
                q = c.measure().get("joints") or c.measure()["joint_pos"]
                q[0] += 0.35
                if name == "dual_yam":
                    q[7] -= 0.35
                job = r.submit("move_j", dict(points=[q]))
                with self.assertRaises(ValueError):
                    r.checkpoint()
                for _ in range(47):
                    r.advance()
                history = np.stack(r.safety.history)
                loads = [np.full(len(trigger), 49.99), np.full(len(trigger), 49.99)]
                loads[phase] = np.array(trigger)
                with patch.object(c, "wrist_forces", side_effect=loads):
                    r.advance()
                self.assertTrue(r.safety.active)
                self.assertEqual(r.safety.last["at_ms"], 47 * 4 + 2 * (phase + 1))
                self.assertEqual(r.safety.last["source_ms"], r.safety.last["at_ms"] - 100)
                self.assertEqual(r.safety.last["arms"], [k for k, v in zip(c.wrists, trigger) if v >= 50])
                goal = history[phase + 1]
                np.testing.assert_allclose(r.safety.path[-1], goal, atol=1e-7)
                if name == "dual_yam":
                    self.assertTrue(np.all(np.abs((goal - c.arm_positions())[[0, 6]]) > 0.01))
                hold = c.target.copy()
                with self.assertRaises(ValueError):
                    r.submit("move_j", dict(points=[q]))
                for _ in range(1200):
                    r.advance()
                    if r.is_idle():
                        break
                self.assertEqual(job["result"].motion, "interrupted")
                self.assertEqual(r.safety.last["status"], "retreated")
                self.assertGreater(r.tick, 48)
                np.testing.assert_allclose(c.arm_positions(), goal, atol=0.06)
                finger = np.setdiff1d(np.arange(len(hold)), c.arm_indices)
                np.testing.assert_array_equal(c.target[finger], hold[finger])
                self.assertEqual(
                    [e.kind for e in self.events],
                    ["motion.begin", "safety.trigger", "safety.end", "motion.end"],
                )

    def test_patch_capabilities_and_solver_history(self):
        from gib.runtime.dynamics import _FlexSolver
        from gib.runtime.session import serial_reason

        device = resolve("franka")
        live = SimpleNamespace(no_lookahead=False)
        patch_info = SimpleNamespace(branch={"patch_sha256": "custom"})
        self.assertEqual(serial_reason(device, patch_info, live), "patch_without_restore")
        patch_info.branch["rewindable"] = True
        self.assertIsNone(serial_reason(device, patch_info, live))
        f = Path(self.enterContext(tempfile.TemporaryDirectory())) / "world"
        scene = Scene()
        scene.rope(
            "rope",
            [[i * 0.02, 0.1, 0.04] for i in range(8)],
            radius=0.005,
            node_mass=0.002,
            color=(40, 90, 60),
        )
        compile_scene(f, "franka", {"initial": scene})
        c = device.create_controller(f, SimpleNamespace(send=lambda event: None), threading.Event())
        with self.assertRaisesRegex(ValueError, "requires"):
            Runtime(c, rewindable=True, patched=True)
        solver = c.sim.solver
        solver.history = np.array([0.0])
        original = _FlexSolver.step

        def step(self, *args, **kwargs):
            self.history += 1
            return original(self, *args, **kwargs)

        def save(self):
            return {"history": self.history}

        def restore(self, values):
            self.history[:] = values["history"]

        self.enterContext(patch.object(_FlexSolver, "step", step))
        self.enterContext(patch.object(_FlexSolver, "save_state", save, create=True))
        self.enterContext(patch.object(_FlexSolver, "restore_state", restore, create=True))
        r = Runtime(c, rewindable=True, patched=True)
        self.assertEqual(solver.history[0], 0.0)
        r.advance()
        cp = r.checkpoint()
        for _ in range(17):
            r.advance()
        r.restore(cp)
        self.assertEqual(solver.history[0], 2.0)
        with patch.object(_FlexSolver, "restore_state", lambda self, values: None):
            r.advance()
            with self.assertRaisesRegex(RuntimeError, "failed to restore"):
                r.restore(cp)

    def test_stuck_and_gripper(self):
        for name in OFFICIAL:
            r = self.robot(name)
            c = r.controller
            if name == "franka":
                job = r.submit("gripper", dict(width=0.02))
            with patch.object(c, "wrist_forces", return_value=np.full(len(c.wrists), 60.0)):
                for _ in range(40):
                    r.advance()
            self.assertEqual(len([e for e in self.events if e.kind == "safety.trigger"]), 1)
            self.assertEqual(r.safety.last["source_ms"], 0)
            self.assertEqual(r.safety.last["status"], "blocked")
            self.assertTrue(r.safety.latched)
            with self.assertRaises(ValueError):
                r.submit("move_j", {})
            r.advance()
            self.assertFalse(r.safety.latched)
            if name == "franka":
                self.assertEqual(job["result"].motion, "interrupted")
            with patch.object(c, "wrist_forces", return_value=np.array([np.nan])):
                with self.assertRaises(FloatingPointError):
                    r.advance()
