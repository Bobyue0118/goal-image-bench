#!/usr/bin/env bash
# Separate dependencies for the restricted system Python exposed by the run tool.
set -euo pipefail
cd "$(dirname "$0")/.."
/usr/bin/python3 -c 'import sys;assert sys.version_info[:2]==(3,12),"Expected system Python 3.12"'
uv pip install --python /usr/bin/python3 --target .venv/agent-site --no-deps \
    numpy==1.26.4 pillow==13.0.0 scipy==1.17.1
