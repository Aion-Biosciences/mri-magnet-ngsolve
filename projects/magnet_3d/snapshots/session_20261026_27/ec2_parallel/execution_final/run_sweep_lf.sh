#!/bin/bash
set -euo pipefail
source /mnt/ngsolve/experiments/ec2_parallel_20261025/runtime_env.sh
exec nice -n 10 "$base/env/bin/python" -B "$base/benchmark_sweep.py" --prefix cold_lf
