"""Withdraw each module along its own axis and seat it in the inclined movement."""

import numpy as np
from layout import GOAL, STOCK, attitude, fixture, mounted
from scipy.spatial.transform import Rotation


def hand(tcp, rotation):
    top = Rotation.from_euler("x", 180, degrees=True)
    return [*(np.multiply(tcp, 0.001)), *(rotation * top).as_quat(scalar_first=True)]


def travel(*points):
    return dict(tool="move_l", points=list(points))


def gap(width):
    return dict(tool="gripper", width=width / 1000)


def transport(name, height, width):
    start, finish = attitude(name), fixture()
    grip = np.array([41, -12, height] if name == "bridge" else [0, 0, height])
    pick = np.add(STOCK[name], start.apply(grip))
    seat = np.add(GOAL[name], grip)

    def draw(distance):
        return hand(pick + start.apply((0, 0, distance)), start)

    def fit(distance, extension=0):
        return hand(mounted(seat + (extension, 0, distance)), finish)

    yield travel(hand((*pick[:2], 252), Rotation.identity()))
    yield gap(width + 12)
    yield travel(draw(62), draw(20), draw(0))
    yield gap(width - 14)
    yield travel(draw(24), draw(64), hand((*pick[:2], 282), Rotation.identity()))
    if name == "crown":
        yield travel(fit(154, 62), fit(0.25, 62), fit(0.25, 48), fit(0.25, 22), fit(0.25))
    else:
        yield travel(fit(155), fit(40), fit(12), fit(0.25 if name == "pinion" else 0.6))
    yield gap(width + 10)
    yield travel(fit(130))


def actions():
    for args in (
        ("centre", 63, 20),
        ("barrel", 59.5, 25),
        ("third", 63, 20),
        ("pinion", 5.5, 28.8),
        ("fourth", 69, 20),
        ("escape", 76, 20),
        ("bridge", 102, 29),
        ("crown", 0, 34),
    ):
        yield from transport(*args)
    yield travel(hand((224, 128, 342), Rotation.identity()))
