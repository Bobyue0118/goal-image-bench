"""Open-loop joint trajectories for the two YAM arms."""

import json
from pathlib import Path


def actions():
    # One row per waypoint, with six angles and one aperture on each side.
    # Turn the right wheel over by its rim and set it back on its pedestal.
    # Lift each rod from the table and turn it upright before insertion.
    # Seat the two centre rods on the far side, then four pairs working
    # towards the front. Seat the last two individually for finger clearance.
    # Load the balls with the left gripper. Turn the second wheel by its journal
    # with the right gripper, align the pads and seat all twelve ends.
    # Finally grasp both rims, lift, turn, and settle the journals in the forks.
    return json.loads((Path(__file__).parent / "assets" / "motion.json").read_text())
