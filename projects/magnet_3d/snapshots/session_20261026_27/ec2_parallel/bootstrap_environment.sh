#!/bin/bash
set -euo pipefail
base=/mnt/ngsolve/experiments/ec2_parallel_20261025
umask 027
mkdir -p "$base"/{bootstrap,downloads,tmp,cache,logs,envs,src,build,results}
export TMPDIR="$base/tmp" XDG_CACHE_HOME="$base/cache" PIP_CACHE_DIR="$base/cache/pip"
export MAMBA_ROOT_PREFIX="$base/mamba" CONDA_PKGS_DIRS="$base/mamba/pkgs" CONDA_ENVS_PATH="$base/envs"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
trap 'printf "{\"stage\":\"bootstrap_failed\",\"exit\":%d}\n" "$?" > "$base/results/bootstrap_status.json"' ERR
printf '{"stage":"micromamba_download"}\n' > "$base/results/bootstrap_status.json"
curl --fail --location --connect-timeout 20 --max-time 180 --retry 2 \
  https://micro.mamba.pm/api/micromamba/linux-64/latest -o "$base/downloads/micromamba.tar.bz2"
sha256sum "$base/downloads/micromamba.tar.bz2" > "$base/results/micromamba.sha256"
tar -xjf "$base/downloads/micromamba.tar.bz2" -C "$base/bootstrap" bin/micromamba
"$base/bootstrap/bin/micromamba" --version
printf '{"stage":"isolated_environment_create"}\n' > "$base/results/bootstrap_status.json"
"$base/bootstrap/bin/micromamba" --no-rc create -y --root-prefix "$base/mamba" \
  --prefix "$base/env" --override-channels -c conda-forge --strict-channel-priority \
  'python=3.11' 'cmake>=3.18,<4' ninja 'gxx_linux-64=13' 'gcc_linux-64=13' \
  'sysroot_linux-64=2.17' numpy scipy psutil threadpoolctl pip occt libopenblas liblapacke
"$base/bootstrap/bin/micromamba" --no-rc list --prefix "$base/env" --explicit > "$base/results/conda-explicit.txt"
"$base/env/bin/python" -B -c 'import sys,platform;print(sys.version);print(platform.libc_ver())'
"$base/env/bin/x86_64-conda-linux-gnu-c++" --version | head -1
"$base/env/bin/cmake" --version | head -1
printf '{"stage":"isolated_toolchain_ready","ngsolve_ready":false}\n' > "$base/results/bootstrap_status.json"
