import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image
from simple_rua.agents.base import Opening
from simple_rua.environment import Goal, TaskSpec
from simple_rua.runner import save_images
from simple_rua.tools.bridge import Bridge


class GoalProtocol(unittest.TestCase):
    def test_order_calibration_and_review(self):
        start = np.zeros((4, 4, 3), dtype=np.uint8)
        for count in (1, 2, 3):
            goals = tuple(
                Goal(label, start + i, {"cx": i * 7})
                for i, label in enumerate(("top", "detail", "side")[:count], 1)
            )
            spec = TaskSpec("test", "", {}, start, 30, goals)
            opening = Opening("", {}, (), {"image_path": "../obs/start.png"}, spec.goal_list())
            root = Path(self.enterContext(tempfile.TemporaryDirectory()))
            (root / "obs").mkdir()
            save_images(spec, root / "obs")
            bridge = Bridge(root, SimpleNamespace(spec=spec), None, False)
            self.assertEqual(opening.images[-1], "../obs/start.png")
            self.assertEqual(len(opening.images), count + 1)
            for i, goal in enumerate(goals, 1):
                res = bridge.dispatch(1, "observe_goal", dict(index=i), {})
                self.assertEqual(res, bridge.dispatch(1, "observe_goal", dict(label=goal.label), {}))
                self.assertEqual(opening.images[i - 1], res["data"]["image_path"])
                self.assertEqual(res["data"]["camera"], goal.calibration)
                with Image.open(root / res["image"]) as image:
                    np.testing.assert_array_equal(image, goal.image)
            self.assertEqual(spec.goal_at(), spec.goal_at(1))
            for bad in (
                {"index": 0},
                {"index": count + 1},
                {"label": "missing"},
                {"index": 1, "label": "top"},
            ):
                with self.assertRaises(ValueError):
                    spec.goal_at(**bad)


class StationContract(unittest.TestCase):
    def test_catalog_matches_server_and_reference(self):
        import asyncio
        import json

        from simple_rua.tools.robot import create_server

        from gib.embodiments import resolve
        from gib.evaluator.flow import program

        for name, size in (("franka", 7), ("dual_yam", 14)):
            device = resolve(name)
            root = Path(self.enterContext(tempfile.TemporaryDirectory()))
            (root / "trace").mkdir()
            spec = TaskSpec("tools", "act", {}, np.zeros((4, 4, 3), np.uint8), 30, tools=device.tools)
            env = SimpleNamespace(spec=spec, validate_actions=lambda actions: None)
            bridge = Bridge(root, env, None, False)
            specs = [v.public(k) for k, v in bridge.catalog.items()]
            (root / "trace/robot_tools.json").write_text(json.dumps(specs))
            server = create_server(root, bridge.allowed)
            mcp = {t.name: t for t in asyncio.run(server.list_tools())}
            self.assertEqual(set(mcp), bridge.allowed)
            for tool in specs:
                self.assertEqual(mcp[tool["name"]].inputSchema, tool["inputSchema"])
            self.assertEqual("arm" in mcp["solve_ik"].inputSchema["required"], name == "dual_yam")
            valid = dict(tool="move_j", points=[[0.0] * size])
            batch = bridge.catalog["execute"]
            self.assertEqual(batch.validate({"actions": [valid]})["actions"], [valid])
            program([valid], name)
            bad = [dict(tool="move_j", points=[[1.0, 2.0]]), dict(tool="move_j", points=[[False] * size])]
            if name == "dual_yam":
                bad.extend([dict(tool="gripper", width=0.02), dict(tool="move_l", points=[[1.0] * 7])])
                self.assertNotIn("gripper", json.dumps(mcp["execute"].inputSchema))
            for invalid in bad:
                with self.assertRaises(ValueError):
                    program([invalid], name)
                with self.assertRaises(ValueError):
                    batch.validate({"actions": [valid, invalid]})
        with self.assertRaises(ValueError):
            resolve("custom")

    def test_composite_order(self):
        from gib.embodiments import resolve

        views = {"external": np.zeros((4, 4, 3)), "left": np.ones((2, 2, 3)), "right": np.full((2, 2, 3), 2)}
        self.assertIs(resolve("franka").compose_observation(views), views["external"])
        image = resolve("dual_yam").compose_observation(views)
        self.assertEqual(image.shape, (6, 4, 3))
        np.testing.assert_array_equal(image[4:, :2], views["left"])
        np.testing.assert_array_equal(image[4:, 2:], views["right"])
