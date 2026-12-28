"""Seat the five modules, close the bridge and insert the square winding stem."""

from layout import GOAL, ORIGIN, STOCK


def move(*points):
    return dict(tool="move_xyzyaw", points=[[x / 1000, y / 1000, z / 1000, 0] for x, y, z in points])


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
        x, y, z = STOCK[name]
        a, b, c = (o + q for o, q in zip(ORIGIN, GOAL[name]))
        if name == "bridge":
            x, y, a, b = x + 41, y - 12, a + 41, b - 12
        z += height
        c += height
        transit = 198 if name == "bridge" else 174
        yield move((x, y, transit))
        yield gap(width + 10)
        yield move((x, y, z))
        yield gap(width - 14)
        if name == "crown":
            c += 0.25
            yield move(
                (x, y, transit),
                (a + 62, b, transit),
                (a + 62, b, c),
                (a + 54, b, c),
                (a + 31, b, c),
                (a + 11, b, c),
                (a, b, c),
            )
        else:
            yield move((x, y, transit), (a, b, transit), (a, b, c + 12), (a, b, c + 0.6))
        yield gap(width + 10)
        yield move((a, b, transit))
    yield move((224, 128, 302))
