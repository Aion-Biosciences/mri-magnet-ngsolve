#!/bin/bash
set -euo pipefail
base=/mnt/ngsolve/experiments/ec2_parallel_20261025
export TMPDIR="$base/tmp" XDG_CACHE_HOME="$base/cache" PIP_CACHE_DIR="$base/cache/pip"
export MAMBA_ROOT_PREFIX="$base/mamba" CONDA_PKGS_DIRS="$base/mamba/pkgs"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export CMAKE_BUILD_PARALLEL_LEVEL=8
export PATH="$base/env/bin:/usr/bin:/bin"
trap 'printf "{\"stage\":\"source_build_failed\",\"exit\":%d,\"line\":%d}\n" "$?" "$LINENO" > "$base/results/build_status.json"' ERR
printf '{"stage":"fetch_pinned_official_source"}\n' > "$base/results/build_status.json"
git clone --depth 1 --branch v6.2.2608 --recurse-submodules --shallow-submodules \
  https://github.com/NGSolve/ngsolve.git "$base/src/ngsolve-6.2.2608"
git -C "$base/src/ngsolve-6.2.2608" rev-parse HEAD > "$base/results/source_commit.txt"
git -C "$base/src/ngsolve-6.2.2608" submodule status --recursive > "$base/results/source_submodules.txt"
printf '{"stage":"configure"}\n' > "$base/results/build_status.json"
cmake -S "$base/src/ngsolve-6.2.2608" -B "$base/build/ngsolve-6.2.2608" -G Ninja \
  -DCMAKE_INSTALL_PREFIX="$base/install" -DCMAKE_PREFIX_PATH="$base/env" \
  -DCMAKE_C_COMPILER="$base/env/bin/x86_64-conda-linux-gnu-cc" \
  -DCMAKE_CXX_COMPILER="$base/env/bin/x86_64-conda-linux-gnu-c++" \
  -DPython3_EXECUTABLE="$base/env/bin/python" -DPython3_ROOT_DIR="$base/env" \
  -DCMAKE_BUILD_TYPE=Release -DUSE_GUI=OFF -DUSE_MPI=OFF -DUSE_OCC=ON \
  -DUSE_MKL=OFF -DUSE_UMFPACK=OFF -DUSE_LAPACK=ON \
  -DLAPACK_LIBRARIES="$base/env/lib/libopenblas.so.0" -DBUILD_STUB_FILES=OFF \
  -DINSTALL_PROFILES=OFF -DUSE_NATIVE_ARCH=ON
printf '{"stage":"build","parallel_jobs":8}\n' > "$base/results/build_status.json"
cmake --build "$base/build/ngsolve-6.2.2608" --parallel 8
printf '{"stage":"install_to_dedicated_prefix"}\n' > "$base/results/build_status.json"
cmake --install "$base/build/ngsolve-6.2.2608"
export PYTHONPATH="$base/install/lib/python3.11/site-packages"
export LD_LIBRARY_PATH="$base/install/lib:$base/env/lib"
"$base/env/bin/python" -B -c 'import ngsolve,netgen,sys;print(sys.version);print("NGSolve",ngsolve.__version__);print("Netgen",netgen.__version__);assert ngsolve.__version__=="6.2.2608"'
printf '{"stage":"same_version_import_passed","headless_test_pending":true}\n' > "$base/results/build_status.json"
