#!/usr/bin/env bash
# The run tool uses a private CPython, independent of the host and Newton.
set -euo pipefail
cd "$(dirname "$0")/.."
test -x .venv/bin/python || { echo "Run uv sync --frozen first" >&2; exit 1; }
export UV_PYTHON_INSTALL_DIR="$PWD/.venv/agent-python"
uv python install --no-bin --compile-bytecode 3.12
# Ignore any activated virtualenv, including the Newton one.
python=$(uv python find --system --managed-python --no-project 3.12)
uv pip install --python "$python" --target .venv/agent-site --no-deps \
    numpy==1.26.4 pillow==13.0.0 scipy==1.17.1
ln -sfn "$python" "$UV_PYTHON_INSTALL_DIR/python"
