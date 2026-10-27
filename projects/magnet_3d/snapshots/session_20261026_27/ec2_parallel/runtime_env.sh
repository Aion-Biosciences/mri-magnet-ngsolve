# Source only within an experiment shell. Does not change user startup files.
base=/mnt/ngsolve/experiments/ec2_parallel_20261025
export PATH="$base/env/bin:/usr/bin:/bin"
export PYTHONPATH="$base/install/lib/python3.11/site-packages"
export LD_LIBRARY_PATH="$base/install/lib:$base/env/lib"
export TMPDIR="$base/tmp" XDG_CACHE_HOME="$base/cache" PIP_CACHE_DIR="$base/cache/pip"
export MAMBA_ROOT_PREFIX="$base/mamba" CONDA_PKGS_DIRS="$base/mamba/pkgs"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
