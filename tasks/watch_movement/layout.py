"""Drawing dimensions in millimetres, measured from the bottom of the case."""

PIVOTS = ((-53, 53), (4, -2), (58, 49), (74, -19), (52, -73))
TEETH = ((48, 18), (42, 18), (34, 18), (30, 16))
LEVELS = (42, 32, 42, 52, 62)
WHEELS = ("barrel", "centre", "third", "fourth", "escape")
FEET = ((-58, -16), (114, 49), (122, -26), (78, -104))
ORIGIN = (0, -28, 8)
STOCK = {
    "barrel": (-216, 110, 8),
    "centre": (-225, -18, 8),
    "third": (-204, -143, 8),
    "fourth": (144, 135, 8),
    "escape": (29, 159, 8),
    "pinion": (319, 111, 24),
    "bridge": (219, -64, -16),
    "crown": (257, 108, 36),
}
GOAL = {name: (*p, 0) for name, p in zip(WHEELS, PIVOTS)}
GOAL.update(pinion=(122, 0, 29), bridge=(0, 0, 0), crown=(171, 0, 29))
