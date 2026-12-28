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
