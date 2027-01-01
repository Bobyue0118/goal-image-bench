"""Seat the closed Panda pads on each plunger and retract to clear the latch."""

from math import pi

from layout import KEYS


def point(index, height):
    x, y, _ = KEYS[index]
    return [x / 1000, y / 1000, height / 1000, 0]


def travel(*points, delay=0):
    return dict(tool="move_xyzyaw", points=list(points), delay_s=delay)


def actions():
    yield dict(tool="gripper", width=0.001)
    yield travel(point(0, 165), point(0, 113))
    for i, wait in enumerate((1.538, 1.032, 0.818)):
        yield travel(point(i, 82), point(i, 113), delay=wait)
        if i < 2:
            yield travel(point(i + 1, 113))
    yield travel(point(2, 215))
    # Return to the opening pose so both the hands and lamps are visible.
    yield dict(tool="move_j", points=[[0.68, -0.4, 0, -2, 0, 1.6, pi / 4]])
    yield dict(tool="gripper", width=0.08)
