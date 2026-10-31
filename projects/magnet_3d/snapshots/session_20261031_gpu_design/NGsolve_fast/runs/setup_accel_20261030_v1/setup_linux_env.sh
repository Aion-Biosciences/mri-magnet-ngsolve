#!/usr/bin/env bash
# Run explicitly inside Ubuntu/WSL2. No solver is launched by this installer.
# System prerequisites (root):
# apt-get install -y libquadmath0 libgomp1 libglu1-mesa libxrender1 libxi6 libxmu6
# Use the Windows NVIDIA driver through WSL; do not install a Linux kernel driver.
set -euo pipefail
RUN_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ENV_ROOT="${NGSOLVE_FAST_ENV:-$HOME/.local/share/ngsolve-fast-envs/$(basename "$RUN_DIR")}"
UV_BIN="${UV_BIN:-$HOME/.local/bin/uv}"
test -x "$UV_BIN"
if [ ! -x "$ENV_ROOT/bin/python" ]; then
    "$UV_BIN" python install 3.11.15
    "$UV_BIN" venv --python 3.11.15 "$ENV_ROOT"
fi
"$UV_BIN" pip sync --python "$ENV_ROOT/bin/python" "$RUN_DIR/requirements-gpu-linux.txt"
NGSOLVE_FAST_ENV="$ENV_ROOT" bash "$RUN_DIR/linux_python.sh" "$RUN_DIR/code/probe_environment.py"
