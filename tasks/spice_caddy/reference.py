"""Pause between placements and after closing the fingers on a resting part."""

import json
from pathlib import Path


def actions():
    stages = json.loads((Path(__file__).parent / "assets" / "trajectory.json").read_text())

    def pair(name, split):
        return stages[name][:split], stages[name][split:]

    grip_dividers, place_dividers = pair("insert_dividers", 11)
    grasp_left, seat_left = pair("fit_left_end", 11)
    grasp_handle, lift_handle = pair("lift_handle", 11)
    grasp_right, seat_right = pair("fit_right_end", 10)
    for points in (
        grip_dividers,
        place_dividers[:16],
        place_dividers[16:],
        stages["pepper"] + stages["salt"],
        stages["paprika"] + grasp_left,
        seat_left,
        stages["key_left"],
        grasp_handle,
        lift_handle + stages["seat_handle"],
        grasp_right,
        seat_right + stages["release"],
        stages["key_right"],
        stages["home"],
    ):
        yield {"tool": "move_j", "points": points}
