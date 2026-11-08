#!/usr/bin/env bash
set -euo pipefail
RUN_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BASE="/home/ubuntu/ngsolve_fast_98mag_roi40_20261108"
ENV_ROOT="$BASE/env"
SITE="$ENV_ROOT/lib/python3.11/site-packages"
CUDA_LIBS="$BASE/deps/nvidia/cu12/lib"
for d in "$SITE"/nvidia/*/lib; do CUDA_LIBS="$CUDA_LIBS:$d"; done
export LD_LIBRARY_PATH="$CUDA_LIBS:${LD_LIBRARY_PATH:-}"
export NGSOLVE_FAST_ENV="$ENV_ROOT" NGSOLVE_FAST_DEPS="$BASE/deps"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME="$RUN_DIR/cache"
export NGSOLVE_RESIDENT_CSR=1 NGSOLVE_SETUP_BACKEND=gpu-assembly
exec "$ENV_ROOT/bin/python" -u -B "$@"
