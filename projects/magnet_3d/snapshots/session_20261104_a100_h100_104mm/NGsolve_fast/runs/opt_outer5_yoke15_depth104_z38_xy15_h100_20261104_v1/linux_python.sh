#!/usr/bin/env bash
set -euo pipefail
RUN_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ENV_ROOT="${NGSOLVE_FAST_ENV:-/home/ubuntu/ngsolve_fast_104_z38_xy15_h100_20261104/env}"
export NGSOLVE_FAST_DEPS="${NGSOLVE_FAST_DEPS:-/home/ubuntu/ngsolve_fast_104_z38_xy15_h100_20261104/deps}"
SITE="$ENV_ROOT/lib/python3.11/site-packages"
CUDA_LIBS="$NGSOLVE_FAST_DEPS/nvidia/cu12/lib"
for d in "$SITE"/nvidia/*/lib "$NGSOLVE_FAST_DEPS"/nvidia/*/lib; do
  if [ -d "$d" ]; then CUDA_LIBS="$CUDA_LIBS:$d"; fi
done
export LD_LIBRARY_PATH="$ENV_ROOT/local-libs/usr/lib/x86_64-linux-gnu:$CUDA_LIBS:${LD_LIBRARY_PATH:-}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
export XDG_CACHE_HOME="/home/ubuntu/ngsolve_fast_104_z38_xy15_h100_20261104/cache"
exec "$ENV_ROOT/bin/python" -u -B "$@"
