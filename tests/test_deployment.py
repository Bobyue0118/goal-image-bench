"""Opt-in real GPU exercises. The tiny scoring fixture checks the control path, not task quality."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from gib.protocol import DEPLOYMENT


@unittest.skipUnless(os.environ.get("GIB_TEST_ISAAC") == "1", "requires an RTX GPU and Isaac Sim")
class Deployment(unittest.TestCase):
    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, "-IB", "-m", "gib.cli", *map(str, args)],
            cwd=self.root,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        self.assertEqual(result.returncode, 0, result.stdout[-3200:])
        return Path(result.stdout.splitlines()[0])

    def test_reference_and_replay(self):
        for station in ("franka", "dual_yam"):
            with self.subTest(station=station), tempfile.TemporaryDirectory() as root:
                self.root = Path(root)
                task = self.cli("new", "smoke", "--station", station)
                manifest = task / "task.toml"
                manifest.write_text(
                    manifest.read_text()
                    .replace("# Set time_limit_s before verification.", "time_limit_s = 8")
                    .replace("goals = []", 'goals = ["top","detail","rear"]')
                )
                (task / "scene.py").write_text("""from gib.sdk import Camera,Scene
def setup(label):
    camera = None if label in ("initial","top") else Camera((.22 if label=="rear" else -.22,-.5,.6),(0,0,0))
    scene = Scene(camera=camera)
    scene.box("marker",(.035,.035,.035),mass=.1,xyz=(0 if label=="initial" else .05,0,.0175))
    return scene
""")
                (task / "reference.py").write_text(
                    """from simple_rua_envs.yam import HOME,joint_pos
def actions():
    q=joint_pos(HOME)
    q[6]=q[13]=.15
    yield dict(tool="move_j",points=[q])
"""
                    if station == "dual_yam"
                    else """def actions():
    yield dict(tool="gripper",width=.012)
"""
                )
                (task / "score.py").write_text("""def score(record,goals):
    assert len(goals)==3 and "marker" in record.last["poses"]
    assert all(e["time_ns"]<=round(record.last["seconds"]*1e9) for e in record.events)
    state=record.last["state"]
    opening = state["joint_pos"][6] if "joint_pos" in state else state["width"]/.08
    return dict(progress=min(1.,max(0.,(1.-opening)/.75)))
""")
                self.cli("preview", task, "--save")
                self.cli("check", task)
                out = self.cli("verify", task)
                report = json.loads((out / "verification.json").read_text())
                self.assertEqual(report["protocol"], DEPLOYMENT)
                self.assertEqual([r["progress"] for r in report["scores"]], [1, 1])
                self.assertTrue(0 < report["partial"]["progress"] < 1)
                original = out / "reference-1"
                scripts = json.loads((original / "scripts/manifest.json").read_text())
                self.assertEqual(scripts["count"], 0)
                self.assertIsNone(scripts["python"])
                replay = self.cli("replay", task, "--run", original)
                matches = json.loads((replay / "comparison.json").read_text())
                self.assertTrue(all(matches.values()))
                self.assertIn("video/timeline.jsonl", matches)
                self.assertIn("events.jsonl", matches)
                self.cli("rescore", task, "--run", original)
