#!/usr/bin/env bash
set -euo pipefail
RUN_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ENV_ROOT="${NGSOLVE_FAST_ENV:-/home/yashiro/.local/share/ngsolve-fast-envs/gpu_adjoint_20261029T123102Z}"
SITE="$ENV_ROOT/lib/python3.11/site-packages"
CUDA_LIBS="/usr/lib/wsl/lib"
for d in "$SITE"/nvidia/*/lib; do CUDA_LIBS="$CUDA_LIBS:$d"; done
export LD_LIBRARY_PATH="$CUDA_LIBS:${LD_LIBRARY_PATH:-}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export PYTHONDONTWRITEBYTECODE=1
export XDG_CACHE_HOME="$RUN_DIR/cache"
export NGSOLVE_RESIDENT_CSR=1
export NGSOLVE_SETUP_BACKEND=gpu-assembly
exec "$ENV_ROOT/bin/python" -u -B "$@"
