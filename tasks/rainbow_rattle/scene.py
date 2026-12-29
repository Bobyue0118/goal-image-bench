"""A twelve-stave rattle with two solid, blind-bored end wheels. Dimensions in mm."""

from functools import lru_cache

import art
import numpy as np
import trimesh as tr
from scipy.spatial import Delaunay
from scipy.spatial.transform import Rotation as R

from gib.sdk import Scene

Y = 165
BENCH = -40
ANGLES = np.deg2rad(15 + 30 * np.arange(12))
PITCH = 65
MOUTH = 8.8
THROAT = 5.95
BORE = 5.8
BALL = 29.6
AXLE = 124
STAGE = 145
ROWS = (9, 10, 11, 0, 1, 2), (8, 7, 6, 5, 4, 3)
TRAY_Y = -141.5
SEATS = 35 * (2.5 - np.arange(6))
ROD_X = 174
ROD_Z = 5.5
COLOURS = (
    "dc5038",
    "ef8335",
    "f4b635",
    "9dbb75",
    "5499bf",
    "8a74ab",
    "b5698d",
    "6b74aa",
    "3c9099",
    "92ae50",
    "e9b032",
    "d86438",
)


def mm(p):
    return np.array(p) * 0.001


def box(p, d):
    return tr.creation.box(extents=mm(d)).apply_translation(mm(p))


def hull(p):
    return tr.convex.convex_hull(mm(p))


def circle(n, r):
    a = np.arange(n) * (2 * np.pi / n)
    return np.column_stack([r * np.cos(a), r * np.sin(a)])


def lathe(profile, sides=64):
    return tr.creation.revolve(mm(profile), sections=sides)


def band(angle, lower, upper, height, z):
    return hull(
        [
            [r * np.cos(a), r * np.sin(a), h]
            for a in [angle - np.pi / 16, angle + np.pi / 16]
            for r in [lower, upper]
            for h in [z, z + height]
        ]
    )


def stand(s):
    pedestal = [band(a, 13.35, 31, STAGE - 86, 0) for a in np.arange(16) * np.pi / 8]
    pedestal.extend(box((x, y, STAGE - 86), (7, 7, 2)) for x in (-16, 16) for y in (-16, 16))
    for name, location in [("jig", (0, BENCH, 0)), ("rest", (207, 85, 0))]:
        art.body(
            s,
            name,
            tr.util.concatenate(pedestal),
            xyz=mm(location),
            mass=0.3,
            fixed=True,
            hulls=pedestal,
            color=(0.41, 0.17, 0.09),
        )
    c = [box((0, 0, 12), (268, 92, 24))]
    for x in (-103, 103):
        c.append(box((x, 0, 68), (22, 62, 88)))
        for sign in (-1, 1):
            # Flare the lips in the last 14 mm to catch the journal on descent.
            edge = [(15, 112), (15, 140), (21, 154), (31, 154), (31, 112)]
            c.append(hull([(x + dx, y * sign, z) for dx in (-11, 11) for y, z in edge]))
    art.body(
        s,
        "stand",
        tr.util.concatenate(c),
        xyz=mm([0, Y, 0]),
        mass=0.90,
        fixed=True,
        hulls=c,
        color=(0.46, 0.23, 0.10),
    )


def walls():
    """Twelve flats per bore. Adjacent sockets share five wall segments."""
    core, rim = [], []
    walls = [[] for _ in range(5)]
    half = np.pi / 12
    arc = np.linspace(-half, half, 5)
    cx, cy = PITCH * np.cos(half), PITCH * np.sin(half)
    for r, z in [(MOUTH, -12.5), (THROAT, -8), (BORE, 4.5)]:
        # Inner and outer flats of all sockets, tangent to the pitch ring.
        core.extend([[x, y, z] for x, y in circle(12, (PITCH - r) / np.cos(half))])
        rim.extend([[80.5 * np.cos(ang), 80.5 * np.sin(ang), z] for ang in arc])
        rim.extend([[PITCH + r, s * (PITCH + r) * np.tan(half), z] for s in (-1, 1)])
        # Reflect the lower half of the +15° socket to form the adjacent one.
        base = np.arange(-5, 1) * np.pi / 6
        x = cx + r * np.cos(base) / np.cos(half)
        y = cy + r * np.sin(base) / np.cos(half)
        for i, segment in enumerate(walls):
            segment.extend([[x[j], s * y[j], z] for j in (i, i + 1) for s in (-1, 1)])
        walls[-1].append([(PITCH + r) / np.cos(half), 0, z])
    yield hull(core)
    for sector in np.arange(12) * np.pi / 6:
        yaw = R.from_rotvec([0, 0, sector])
        yield hull(R.from_rotvec([0, 0, sector + half]).apply(rim))
        for segment in walls:
            yield hull(yaw.apply(segment))


def plate_mesh():
    centres = PITCH * np.column_stack((np.cos(ANGLES), np.sin(ANGLES)))
    outer = circle(144, 79.0)
    corner = 1 / np.cos(np.pi / 12)
    rings = [outer] + [centre + circle(12, MOUTH * corner) for centre in centres]
    xy = np.vstack(rings)
    tris = Delaunay(xy).simplices
    keep = (np.linalg.norm(xy[tris].mean(axis=1)[:, None] - centres, axis=2) > MOUTH).all(axis=1)
    vertices = [[x, y, -12.5] for x, y in xy]
    faces = tris[keep, ::-1].tolist()

    def connect(a, b):
        for i, j, k, n in zip(a, np.roll(a, -1), b, np.roll(b, -1), strict=True):
            faces.extend([[i, j, k], [j, n, k]])

    def cap(ids):
        for k in range(1, len(ids) - 1):
            faces.append([ids[0], ids[k], ids[k + 1]])

    offset = 0
    for k, ring in enumerate(rings):
        ids = np.arange(len(ring)) + offset
        offset += len(ring)
        if k == 0:
            profile = [(80, -12.1), (80.5, -11), (80.5, 11), (80, 12.1), (79, 12.5)]
        else:
            ids = ids[::-1]
            profile = [(THROAT * corner, -8), (BORE * corner, 4.5)]
        for radius, z in profile:
            next_ids = np.arange(len(ring)) + len(vertices)
            center = centres[k - 1] if k else np.zeros(2)
            layer = center + circle(len(ring), radius)
            if k:
                layer = layer[::-1]
            vertices.extend([[x, y, z] for x, y in layer])
            connect(ids, next_ids)
            ids = next_ids
        cap(ids)
    plate = tr.Trimesh(mm(vertices), faces, process=False)
    assert plate.is_volume
    spindle = lathe([(0, 12.5), (12, 12.5), (12, 55.5), (11, 56.5), (0, 56.5)])
    return tr.util.concatenate([plate, spindle])


@lru_cache
def wheel():
    c = [
        tr.creation.cylinder(0.0805, 0.008, sections=48).apply_translation([0, 0, 0.0085]),
        tr.creation.cylinder(0.012, 0.044, sections=32).apply_translation([0, 0, 0.0345]),
    ]
    c.extend(walls())
    # Small hardwood feet between sockets protect the drilled face when laid flat.
    for x, y in circle(6, 74)[[1, 2, 4, 5]]:
        pad = lathe([(0, -13.7), (5.4, -13.7), (6.2, -13.0), (6.2, -12.5), (0, -12.5)], 16)
        c.append(pad.apply_translation(mm((x, y, 0))))
    return plate_mesh(), c


def setup(label: str) -> Scene:
    s = Scene(camera=None)
    stand(s)
    mounted = label == "rattle"
    for d, key in [(-1, "disc_left"), (1, "disc_right")]:
        p = (0, BENCH, STAGE + 72.5 * d)
        angle = 90 * (d - 1)
        if mounted:
            p = (72.5 * d, Y, AXLE)
            angle = d * 90
        elif d == 1:
            p = (207, 85, STAGE - 72.5)
            angle = -180 if label == "initial" else 0
        mesh, parts = wheel()
        art.body(
            s,
            key,
            mesh,
            xyz=mm(p),
            xyzw=R.from_euler("y", angle, degrees=True).as_quat(),
            hulls=parts,
            mass=0.226,
            friction=0.58,
            color=(0.86, 0.61, 0.32),
        )
        s.visual(key, tr.util.concatenate(parts[-4:]), color=(0.41, 0.21, 0.12), roughness=0.47)
    for i, a in enumerate(ANGLES):
        ca, sa = PITCH * np.cos(a), PITCH * np.sin(a)
        if mounted:
            p = (0, Y - sa, AXLE + ca)
        elif label == "initial":
            side = 0 if i in ROWS[0] else 1
            p = ((2 * side - 1) * ROD_X, TRAY_Y + SEATS[ROWS[side].index(i)], ROD_Z)
        else:
            p = (-ca, BENCH - sa, STAGE)
        rod = lathe(
            [
                (0, -77),
                (2.4, -77),
                (3.75, -76.65),
                (4.5, -76.05),
                (5.5, -75.15),
                (5.5, 75.15),
                (4.5, 76.05),
                (3.75, 76.65),
                (2.4, 77),
                (0, 77),
            ],
            24,
        )
        art.body(
            s,
            f"rod{i}",
            rod,
            xyz=mm(p),
            xyzw=R.from_euler("y", 90 * (mounted or label == "initial"), degrees=True).as_quat(),
            mass=0.013,
            friction=0.52,
            color=(np.frombuffer(bytes.fromhex(COLOURS[i]), dtype=np.uint8) / 255) ** 2.2,
        )
    for i, d in enumerate((-1, 1), 1):
        if mounted:
            p = (d * 30, Y, AXLE - 31.9)
        elif label == "initial":
            p = (-214, 50 + d * 40, BALL)
        else:
            p = (d * 29.65, BENCH, STAGE - 60 + BALL)
        b = tr.creation.icosphere(2, BALL * 0.001)
        art.body(s, f"marble{i}", b, xyz=mm(p), mass=0.055, friction=0.45, color=(0.80, 0.40, 0.12))
    return s
