#!/bin/bash
set -euo pipefail
base=/mnt/ngsolve/experiments/ec2_parallel_20261025
source "$base/runtime_env.sh"
export CMAKE_BUILD_PARALLEL_LEVEL=8
trap 'printf "{\"stage\":\"source_build_failed\",\"exit\":%d,\"line\":%d}\n" "$?" "$LINENO" > "$base/results/build_status.json"' ERR
printf '{"stage":"configure_glibc_macro_compatibility"}\n' > "$base/results/build_status.json"
cmake -S "$base/src/ngsolve-6.2.2608" -B "$base/build/ngsolve-6.2.2608" -DCMAKE_CXX_FLAGS="-include $base/compat/glibc_minor_compat.h"
printf '{"stage":"build","parallel_jobs":8,"resume":2}\n' > "$base/results/build_status.json"
cmake --build "$base/build/ngsolve-6.2.2608" --parallel 8
cmake --install "$base/build/ngsolve-6.2.2608"
"$base/env/bin/python" -B -c 'import ngsolve,netgen,sys;print(sys.version);print("NGSolve",ngsolve.__version__);print("Netgen",netgen.__version__);assert ngsolve.__version__=="6.2.2608"'
printf '{"stage":"same_version_import_passed","headless_test_pending":true}\n' > "$base/results/build_status.json"
