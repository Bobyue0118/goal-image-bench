"""Open-loop joint plans for the stock YAMs."""

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as R
from yam_arena import ik

HOME = [0, 1, 1, -0.6, 0, 0, 1]
FRAME = R.from_euler("z", 90, degrees=True)
LEFT = -1
RIGHT = 1


def ry(a):
    return R.from_euler("y", a, degrees=True)


def down(side, angle=0):
    return ry(angle) * R.from_euler("z", side * 90, degrees=True) * R.from_euler("x", 180, degrees=True)


def pose(side, point, rotation, gap, seed=None):
    """Solve the public TCP kinematics. Cartesian arguments and jaw gaps are in mm."""
    p = FRAME.inv().apply((np.asarray(point) - [side * 305, -300, 2.5]) * 0.001)
    r = FRAME.inv() * rotation

    def error(q):
        xyz, basis = ik.tcp_pose(q)
        return np.r_[xyz - p, 0.2 * (r * R.from_matrix(basis).inv()).as_rotvec()]

    q0 = seed if seed is not None else [side * 0.75, 1.8, 1.6, -1.1, 0, -side * 0.75]
    sol = least_squares(error, q0, bounds=(ik.LOWER, ik.UPPER), gtol=1e-11)
    if np.linalg.norm(sol.fun) > 1e-5:
        raise ValueError((point, gap, sol.x, sol.fun))
    arm = sol.x.tolist() + [gap / 93.9]
    return arm + HOME if side < 0 else HOME + arm


def strike():
    """Pinch the paddle box vertically, back clear of the span, then roll half a turn."""

    def hand(y, z, gap=8, roll=90, x=0):
        rot = R.from_euler("x", -90, degrees=True) * R.from_euler("z", roll, degrees=True)
        return pose(LEFT, [x, y, z], rot, gap, [-1.4, 2, 0.68, 1.4, -1.4, np.deg2rad(roll)])

    yield dict(
        tool="move_j",
        points=[
            hand(-108, 253, 28),
            hand(-108, 164, 28),
            hand(-105, 111, 28),
            hand(-76, 111, 28),
            hand(-54, 111, 28),
            hand(-39, 111, 28),
            hand(-39, 111, 28),
            hand(-39, 111),
            hand(-39, 111),
            hand(-45, 111),
            hand(-51, 111),
            hand(-62, 110),
            hand(-78, 110),
            hand(-96, 109),
            hand(-115, 109),
            hand(-115, 146),
            hand(-113, 151, 8, 0),
            hand(-113, 151, 8, -90),
            hand(-101, 103, 8, -90, 5),
            hand(-89, 95, 8, -90, 6),
            hand(-76, 93, 8, -90, 5),
            hand(-70, 93, 8, -90, 4),
            hand(-70, 93, 30, -90, 4),
            hand(-99, 93, 30, -90, 4),
            hand(-115, 134, 30, -90),
            hand(-108, 253, 30, -90),
            HOME + HOME,
        ],
    )


def launch():
    """Lift the packet off its broadside and turn its cabin down onto the stand."""

    def carry(y, z, angle=-90, gap=8, x=0):
        r = R.from_euler("x", angle - 90, degrees=True) * R.from_euler("z", 90, degrees=True)
        seed = [-1.4, 2, 0.68, 1.4, -1.4, np.pi / 2] if angle > -35 else None
        return pose(LEFT, [x, y, z], r, gap, seed)

    yield dict(
        tool="move_j",
        points=[
            carry(-135, 180, -90, 38),
            carry(-135, 109, -90, 38),
            carry(-135, 72, -90, 33),
            carry(-135, 59, -90, 33),
            carry(-135, 59),
            carry(-135, 59),
            carry(-135, 112),
            carry(-118, 163),
            carry(-112, 170, -75),
            carry(-103, 170, -55),
            carry(-100, 170, -35),
            carry(-100, 170, -15),
            carry(-95, 170, -9),
            carry(-90, 170, -5),
            carry(-90, 170, -3),
            carry(-90, 170, -1),
            carry(-100, 170, 0),
            carry(-94, 145, 0, x=-3),
            carry(-81, 126, 0, x=-5),
            carry(-69, 119, 0, x=-5),
            carry(-53, 111, 0, 8, -5),
            carry(-53, 111, 0, 8, -5),
            carry(-53, 111, 0, 33, -5),
            carry(-64, 111, 0, 33),
            carry(-100, 120, 0, 33),
            carry(-108, 253, 0, 33),
            HOME + HOME,
        ],
    )


def pair(x, y, z, w=46, a=0, yaw=0, pivot=0):
    """Synchronized mirrored TCP targets, with the two wrists leaning apart."""

    def one(side):
        r = R.from_euler("z", side * yaw, degrees=True)
        off = r.apply([side * (x - pivot), 0, 0])
        return pose(side, np.array([side * pivot, y, z]) + off, r * down(side, side * a), w)

    return one(LEFT)[:7] + one(RIGHT)[7:]


def seats():
    """Fit the springers together, leaving the centre clear for the inverted hull."""

    def splay(x, y, z, w=46, a=0):
        yaw = 38 if y == -148 else 17 if y == -139 else 0
        return pair(x, y, z, w, 10 + a, yaw, 142 if y == -148 else x)

    yield dict(
        tool="move_j",
        points=[
            splay(139, -148, 193, 77),
            splay(139, -148, 116, 77),
            splay(139, -148, 84, 85),
            splay(139, -148, 54, 85),
            splay(139, -148, 48, 85),
            splay(139, -148, 48, 77),
            splay(139, -148, 48),
            splay(139, -148, 48),
            splay(139, -148, 89),
            splay(139, -148, 157),
            splay(120, -139, 214, 46, 6),
            splay(87, -110, 216, 46, 6),
            splay(64, -72, 212, 46, 6),
            splay(64, -37, 200, 46, 5),
            splay(66, 0, 189),
            splay(68, 2, 168),
            splay(72, 2, 152),
            splay(73, 2, 149),
            splay(74, 2, 149),
            splay(74, 2, 149),
            splay(74, 2, 149, 80),
            splay(74, 2, 169, 80),
            splay(74, 2, 184, 80),
            splay(114, -8, 196, 73),
            HOME + HOME,
        ],
    )


def arch():
    """Pick each haunch on its sloping bed and rotate to match the extrados."""
    yield dict(
        tool="move_j",
        points=[
            pair(142, 65, 218, 84, 22),
            pair(137, 118, 171, 84, 22, yaw=-35, pivot=137),
            pair(137, 118, 108, 84, yaw=-35, pivot=137),
            pair(137, 118, 62, 84, yaw=-35, pivot=137),
            pair(137, 118, 34, 84, yaw=-35, pivot=137),
            pair(137, 118, 24, 79, yaw=-35, pivot=137),
            pair(137, 118, 24, 79, yaw=-35, pivot=137),
            pair(137, 118, 24, yaw=-35, pivot=137),
            pair(137, 118, 24, yaw=-35, pivot=137),
            pair(137, 118, 66, yaw=-35, pivot=137),
            pair(137, 118, 125, yaw=-35, pivot=137),
            pair(137, 118, 166, 46, 15, yaw=-35, pivot=137),
            pair(117, 104, 183, 46, 22, yaw=-17, pivot=117),
            pair(93, 82, 193, 46, 23.2),
            pair(62, 47, 198, 46, 23.2),
            pair(42, 10, 194, 46, 23.2),
            pair(42, 0, 175, 46, 23.2),
            pair(42, 0, 159, 46, 23.2),
            pair(44, 0, 152, 46, 23.2),
            pair(44, 0, 152, 46, 23.2),
            pair(44, 0, 152, 80, 23.2),
            pair(44, 0, 178, 80, 23.2),
            pair(61, 0, 208, 80, 23.2),
            HOME + HOME,
        ],
    )


def key():
    """Press the tapered lock between the two temporarily supported voussoirs."""

    def wrist(x, y, z, w=46):
        return pose(LEFT, [x, y, z], down(LEFT, -28), w)

    yield dict(
        tool="move_j",
        points=[
            wrist(-116, 57, 211, 82),
            wrist(-72, 130, 154, 82),
            wrist(-64, 164, 105, 82),
            wrist(-61, 179, 61, 82),
            wrist(-61, 179, 34, 82),
            wrist(-61, 179, 22, 82),
            wrist(-61, 179, 22, 82),
            wrist(-61, 179, 22),
            wrist(-61, 179, 22),
            wrist(-61, 179, 69),
            wrist(-62, 157, 120),
            wrist(-61, 125, 165),
            wrist(-45, 87, 193),
            wrist(-27, 59, 208),
            wrist(-4, 18, 209),
            wrist(-4, 0, 198),
            wrist(-4, 0, 175),
            wrist(-4, 0, 165),
            wrist(-4, 0, 161),
            wrist(-4, 0, 158),
            wrist(-4, 0, 157),
            wrist(-4, 0, 154),
            wrist(-4, 0, 151),
            wrist(-4, 0, 150),
            wrist(-4, 0, 150, 80),
            wrist(-4, 0, 179, 80),
            wrist(-24, 0, 206, 80),
            HOME + HOME,
        ],
    )


def traffic():
    """Take the coupe by the roof and park on the closed arch."""

    def wrist(x, y, z, w=23):
        return pose(RIGHT, [x, y, z], down(RIGHT, 29), w)

    yield dict(
        tool="move_j",
        points=[
            wrist(116, 57, 211, 65),
            wrist(54, 111, 168, 65),
            wrist(40, 110, 103, 65),
            wrist(40, 110, 61, 65),
            wrist(40, 110, 34, 65),
            wrist(40, 110, 29, 65),
            wrist(40, 110, 29, 65),
            wrist(40, 110, 29),
            wrist(40, 110, 29),
            wrist(40, 110, 69),
            wrist(40, 110, 134),
            wrist(40, 110, 167),
            wrist(45, 87, 193),
            wrist(27, 59, 215),
            wrist(4, 18, 225),
            wrist(4, 0, 212),
            wrist(4, 0, 198),
            wrist(4, 0, 196),
            wrist(4, 0, 196, 60),
            wrist(4, 0, 210, 60),
            wrist(36, 0, 226, 60),
            HOME + HOME,
        ],
    )


def bank(side, source, target, gap, height, lift, offset=0):
    """Carry a block between two top grasps, clearing its loose neighbours."""
    x, y, theta = source
    end, ey, base = target
    opened = min(92, gap + 28)
    closed = gap - 8

    def at(t, z, width=closed):
        yaw = R.from_euler("z", theta * (1 - t), degrees=True)
        point = np.array([x + (end - x) * t, y + (ey - y) * t, z]) + yaw.apply([offset, 0, 0])
        return pose(side, point, yaw * down(side), width)

    return [
        at(0, lift, opened),
        at(0, height + 62, opened),
        at(0, height + 42, opened),
        at(0, height + 27, opened),
        at(0, height + 14, opened),
        at(0, height + 5, opened),
        at(0, height, opened),
        at(0, height, opened),
        at(0, height),
        at(0, height),
        at(0, height + 26),
        at(0, (height + lift) / 2),
        at(0, lift),
        at(0.25, lift + 18),
        at(0.50, lift + 20),
        at(0.75, lift + 18),
        at(1, lift),
        at(1, (height + base + lift) / 2),
        at(1, height + base + 13),
        at(1, height + base + 2),
        at(1, height + base + 1),
        at(1, height + base + 1, opened),
        at(1, height + base + 19, opened),
        at(1, lift, opened),
        HOME + HOME,
    ]


def together(left, right):
    return [a[:7] + b[7:] for a, b in zip(left, right, strict=True)]


def banks():
    """Set the canal, stand, piers, seats and ramps. The drop points compensate for servo lag."""
    yield dict(tool="move_j", points=bank(LEFT, (-119, -3, 24), (4, -6, 0), 72, 46, lift=126))
    yield dict(tool="move_j", points=bank(RIGHT, (109, -9, -26), (-2, 12, 68), 30, 15, lift=131))
    yield dict(
        tool="move_j",
        points=together(
            bank(LEFT, (-287, -97, -18), (-137, 8, 0), 64, 47, lift=126),
            bank(RIGHT, (292, 15, -39), (137, 8, 0), 64, 47, lift=126),
        ),
    )
    # At the inner seats, approach with one arm at a time to keep the wrists clear.
    yield dict(tool="move_j", points=bank(LEFT, (-350, 31, 24), (-81, 3, 68), 60, 19, lift=134))
    yield dict(tool="move_j", points=bank(RIGHT, (222, 142, 17), (81, 3, 68), 60, 19, lift=134))
    yield dict(
        tool="move_j",
        points=together(
            bank(LEFT, (-255, 104, 42), (-155, 4, 68), 60, 54, lift=158, offset=17),
            bank(RIGHT, (272, -115, -29), (155, 4, 68), 60, 54, lift=158, offset=-17),
        ),
    )


def actions():
    yield from banks()
    yield from launch()
    yield from seats()
    yield from arch()
    yield from key()
    yield from strike()
    yield from traffic()
