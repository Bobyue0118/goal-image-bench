"""I2RT YAM station data for Newton."""
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
ASSET_DIR = PACKAGE_DIR / "assets" / "yam"
YAM_URDF = ASSET_DIR / "yam_arm.urdf"
