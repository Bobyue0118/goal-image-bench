import numpy as np

DEFAULT_GRIPPER = "panda80"
GRIPPERS = {DEFAULT_GRIPPER: 0.08}  # Maximum total gap in metres.
HOME = np.r_[[0.68, -0.4, 0, -2, 0, 1.6, np.pi / 4], np.full(2, GRIPPERS[DEFAULT_GRIPPER] / 2)]
WIDTH, HEIGHT = 960, 720  # Preserve the 4:3 field of view.
PHYSICS_HZ = 250
ARM_DAMPING = 85
POSITION_ITERATIONS = 255
CONTACT_OFFSET_M = .002
CAMERA_HZ = 30
