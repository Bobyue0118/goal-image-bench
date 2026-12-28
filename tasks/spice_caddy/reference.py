"""Stop for feedback between operations while keeping each handoff continuous."""

import json
from pathlib import Path


def actions():
    stages = json.loads((Path(__file__).parent / "assets" / "trajectory.json").read_text())
    for group in (
        ("pepper", "salt", "paprika"),
        ("fit_left_end", "key_left"),
        ("lift_handle", "seat_handle"),
        ("fit_right_end", "release"),
        ("key_right", "home"),
    ):
        yield {"tool": "move_j", "points": [pair for stage in group for pair in stages[stage]]}
