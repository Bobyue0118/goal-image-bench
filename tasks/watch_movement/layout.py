"""Drawing dimensions in millimetres, measured from the bottom of the case."""

PIVOTS = ((-53, 53), (4, -2), (58, 49), (74, -19), (52, -73))
TEETH = ((48, 18), (42, 18), (34, 18), (30, 16))
LEVELS = (42, 32, 42, 52, 62)
WHEELS = ("barrel", "centre", "third", "fourth", "escape")
FEET = ((-58, -16), (114, 49), (122, -26), (78, -104))
ORIGIN = (0, -28, 8)
STOCK = {
    "barrel": (-216, 110, 31),
    "centre": (-225, -18, 31),
    "third": (-204, -143, 31),
    "fourth": (144, 135, 31),
    "escape": (29, 159, 31),
    "pinion": (319, 111, 24),
    "bridge": (219, -64, -16),
    "crown": (257, 108, 36),
}
GOAL = {name: (*p, 0) for name, p in zip(WHEELS, PIVOTS)}
GOAL.update(pinion=(122, 0, 29), bridge=(0, 0, 0), crown=(171, 0, 29))

# Wheels rest on canted arbour stands. Angles are inclination and index in degrees.
SEATS = dict(barrel=(-23, 33), centre=(-23, -26), third=(-14, 33), fourth=(-14, -26), escape=(12, 23))


def attitude(name):
    from scipy.spatial.transform import Rotation

    tilt, index = SEATS[name]
    return Rotation.from_euler("XZ", (tilt, index), degrees=True)
