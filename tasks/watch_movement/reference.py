"""Seat the five modules, close the bridge and insert the square winding stem."""

import numpy as np
from layout import GOAL, ORIGIN, SEATS, STOCK, YAW, attitude
from scipy.spatial.transform import Rotation


def transport(name, height, width):
    start = np.array(STOCK[name])
    target = np.add(ORIGIN, GOAL[name]) + [0, 0, height]
    r = attitude(name)
    top = Rotation.from_euler("x", 180, degrees=True)

    def pose(z):
        return [*((start + r.apply([0, 0, height + z])) / 1000), *(r * top).as_quat(scalar_first=True)]

    yield move((*start[:2], 203))
    yield gap(width + 12)
    yield dict(tool="move_l", points=[pose(54), pose(18), pose(0)])
    yield gap(width - 14)
    yield dict(
        tool="move_l",
        points=[pose(22), pose(50), pose(65), [start[0] / 1000, start[1] / 1000, 0.208, 0, 1, 0, 0]],
    )
    a, b, c = target
    yield move((a, b, 183), (a, b, c + 12), (a, b, c + 0.6))
    yield gap(width + 10)
    yield move((a, b, 176))


def move(*points):
    def waypoint(x, y, z, yaw=0):
        return [x / 1000, y / 1000, z / 1000, yaw]

    return dict(tool="move_xyzyaw", points=[waypoint(*point) for point in points])


def gap(width):
    return dict(tool="gripper", width=width / 1000)


def actions():
    for name, height, width in (
        ("centre", 63, 20),
        ("barrel", 59.5, 25),
        ("third", 63, 20),
        ("pinion", 5.5, 28.8),
        ("fourth", 69, 20),
        ("escape", 76, 20),
        ("bridge", 102, 29),
        ("crown", 0, 34),
    ):
        if name in SEATS:
            yield from transport(name, height, width)
            continue
        x, y, z = STOCK[name]
        a, b, c = (o + q for o, q in zip(ORIGIN, GOAL[name]))
        if name == "bridge":
            dx, dy, _ = attitude(name).apply([41, -12, 0])
            x, y, a, b = x + dx, y + dy, a + 41, b - 12
        z += height
        c += height
        transit = 198 if name == "bridge" else 174
        yaw = YAW[name]
        yield move((x, y, transit, yaw))
        yield gap(width + 10)
        yield move((x, y, z, yaw))
        yield gap(width - 14)
        if name == "crown":
            c += 0.25
            yield move(
                (x, y, transit, yaw),
                (a + 62, b, transit),
                (a + 62, b, c),
                (a + 54, b, c),
                (a + 31, b, c),
                (a + 11, b, c),
                (a, b, c),
            )
        else:
            yield move((x, y, transit, yaw), (a, b, transit), (a, b, c + 12), (a, b, c + 0.6))
        yield gap(width + 10)
        yield move((a, b, transit))
    yield move((224, 128, 302))
