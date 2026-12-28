"""Drawing dimensions in millimetres, measured from the bottom of the case."""

PIVOTS = ((-53, 53), (4, -2), (58, 49), (74, -19), (52, -73))
TEETH = ((48, 18), (42, 18), (34, 18), (30, 16))
LEVELS = (42, 32, 42, 52, 62)
WHEELS = ("barrel", "centre", "third", "fourth", "escape")
FEET = ((-58, -16), (114, 49), (122, -26), (78, -104))
ORIGIN = (0, -28, 8)
STOCK = {
    "barrel": (-274, 167, 53),
    "centre": (-336, -14, 57),
    "third": (-210, -193, 53),
    "fourth": (205, 181, 52),
    "escape": (-55, 225, 56),
    "pinion": (389, 79, 24),
    "bridge": (226, -90, -16),
    "crown": (345, 180, 36),
}
GOAL = {name: (*p, 0) for name, p in zip(WHEELS, PIVOTS)}
GOAL.update(pinion=(122, 0, 29), bridge=(0, 0, 0), crown=(171, 0, 29))

# Axis azimuth, inclination and rotation around the arbor in degrees.
SEATS = {
    "barrel": (-81, -25, 122),
    "centre": (24, -26, -56),
    "third": (-39, -23, 74),
    "fourth": (81, -23, -45),
    "escape": (-84, 24, 118),
}
YAW = {"pinion": -34, "bridge": 38, "crown": 29}


def attitude(name):
    from scipy.spatial.transform import Rotation

    if name in SEATS:
        return Rotation.from_euler("ZXZ", SEATS[name], degrees=True)
    return Rotation.from_euler("z", YAW[name], degrees=True)


TILT = (19, -14, 28)
LIFT = 94


def fixture():
    from scipy.spatial.transform import Rotation

    return Rotation.from_euler("xyz", TILT, degrees=True)


def mounted(local):
    return fixture().apply(local) + (ORIGIN[0], ORIGIN[1], ORIGIN[2] + LIFT)
