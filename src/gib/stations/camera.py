"""Fixed station sensors. Only the external pinhole is task configurable."""

from pathlib import Path

from gib.embodiments import resolve

ASSETS = Path(__file__).parent / "panda"
TABLE_Z = 0.74


def external(station_id, camera):
    default = resolve(station_id).external()
    if camera is None:
        return default
    from gib.sdk import Camera

    if type(camera) is not Camera:
        raise ValueError("Only a third-person Camera is configurable")
    return camera.calibration(default)
