"""Reference press that launches the ball into the moving gold target."""

from math import pi

from layout import BUTTON


def point(z):
    return [BUTTON[0] / 1000, BUTTON[1] / 1000, z / 1000, 0]


def travel(*points, delay=0):
    return dict(tool="move_xyzyaw", points=list(points), delay_s=delay)


def _actions(wait):
    yield dict(tool="gripper", width=0.001)
    yield travel(point(122), point(88))
    # The 8 mm stroke maps to roughly 6.4 m/s. The muzzle-to-wheel flight is
    # short, so the press is scheduled close to the pictured 8.400 s instant.
    yield travel(point(73), delay=wait)
    yield travel(point(100), delay=0.18)
    yield dict(tool="move_j", points=[[0.68, -0.4, 0, -2, 0, 1.6, pi / 4]])
    yield dict(tool="gripper", width=0.08)


def actions():
    yield from _actions(5.82)


def partial_actions():
    # A 30 ms timing perturbation gives a reproducible, genuine partial hit.
    yield from _actions(5.85)
