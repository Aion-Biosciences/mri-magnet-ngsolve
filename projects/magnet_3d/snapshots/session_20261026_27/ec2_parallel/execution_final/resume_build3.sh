#!/bin/bash
set -euo pipefail
base=/mnt/ngsolve/experiments/ec2_parallel_20261025
source "$base/runtime_env.sh"
export CMAKE_BUILD_PARALLEL_LEVEL=8
unset MKLROOT
trap 'printf "{\"stage\":\"source_build_failed\",\"exit\":%d,\"line\":%d}\n" "$?" "$LINENO" > "$base/results/build_status.json"' ERR
printf '{"stage":"configure_isolated_OpenBLAS"}\n' > "$base/results/build_status.json"
cmake -S "$base/src/ngsolve-6.2.2608" -B "$base/build/ngsolve-6.2.2608" \
  -DCMAKE_CXX_FLAGS="-include $base/compat/glibc_minor_compat.h" \
  -DBLA_VENDOR=OpenBLAS -DBLA_STATIC=OFF \
  -DBLAS_LIBRARIES="$base/env/lib/libopenblas.so.0" \
  -DLAPACK_LIBRARIES="$base/env/lib/libopenblas.so.0" \
  -DCMAKE_IGNORE_PREFIX_PATH=/home/ec2-user/anaconda3
printf '{"stage":"build","parallel_jobs":8,"resume":3}\n' > "$base/results/build_status.json"
cmake --build "$base/build/ngsolve-6.2.2608" --parallel 8
cmake --install "$base/build/ngsolve-6.2.2608"
"$base/env/bin/python" -B -c 'import ngsolve,netgen,sys;print(sys.version);print("NGSolve",ngsolve.__version__);print("Netgen",netgen.__version__);assert ngsolve.__version__=="6.2.2608"'
printf '{"stage":"same_version_import_passed","headless_test_pending":true}\n' > "$base/results/build_status.json"
