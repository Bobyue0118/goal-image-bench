"""Optionally load reviewed Newton material changes from a private per-run tree."""

import os
from pathlib import Path

if branch := os.environ.get("GIB_RUNTIME"):
    __path__.insert(0, str(Path(branch).resolve(strict=True)))
