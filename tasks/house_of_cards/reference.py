"""Open-loop public Dual YAM motions. No scene access or physics overrides."""

import json
from pathlib import Path


def actions():
    # Each row gives six joint angles and a normalized opening for each arm.
    # The paired hands turn the two cards in flight and release them together.
    stages = json.loads((Path(__file__).parent / "assets" / "trajectory.json").read_text())
    for stage in ("base_left", "base_right", "bridge", "top"):
        # Only the span is placed one-handed. Both arms finish each stage at home.
        yield {"tool": "move_j", "points": stages[stage]}
