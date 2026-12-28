"""Official station IDs only. Static PR checks must not import the simulator."""

from functools import cache
from importlib import import_module

OFFICIAL = {"franka": "Franka", "dual_yam": "DualYam"}


@cache
def resolve(station):
    if station not in OFFICIAL:
        raise ValueError(f"Unknown official station {station!r}")
    return getattr(import_module(f"{__name__}.{station}"), OFFICIAL[station])()
