"""Open-loop joint trajectories for the two YAM arms."""

import json
from pathlib import Path


def actions():
    # One row per waypoint, with six angles and one aperture on each side.
    # First seat the two centre rods on the far side, then four pairs working
    # towards the front. Seat the last two individually for finger clearance.
    # The left gripper drops each ball and the right lowers the second disc.
    # Finally grasp both rims, lift, turn, and settle the journals in the forks.
    return json.loads((Path(__file__).parent / "assets" / "motion.json").read_text())
