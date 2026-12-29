"""Sliding timber joints. One drawing unit is 1.25 mm."""

SCALE = 1.25

# Upper section, side of the loading pocket, foot length, foot width, throat width.
KEYS = {"balcony": (1, 20, 28, 18), "attic": (-1, 14, 24, 14)}
SOCKETS = {"gallery": "balcony", "balcony": "attic"}


def timbers(name, height, u, v):
    """The same timber dimensions drive both contact and visible surfaces."""
    if name in KEYS:
        _, length, width, gap = KEYS[name]
        yield "cedar", 0, 0, -10, -6, length, width
        yield "lacquer", 0, 0, -6, 0, length, gap - 8
    if name in SOCKETS:
        side, length, _, gap = KEYS[SOCKETS[name]]
        # A blind stop leaves 5 mm of travel past centre. Two overhanging
        # cheeks enclose the foot with a 3.75 mm gap for sliding before release.
        stop = length / 2 + 4
        yield "cedar", -side * (u / 2 + stop) / 2, 0, height - 12, height, u / 2 - stop, v
        for s in (-1, 1):
            yield "vermilion", -3 * side, s * (v + gap) / 4, height - 3, height, length + 2, (v - gap) / 2
