"""Prepare reviewed deployment scripts locally; no network operations."""
from pathlib import Path
import datetime,json
P=Path(__file__).resolve().parents[1]
R=P/'runs/opt_3mm6seg_raise_addlower_depth70_roi36_gpu_20261107_v1'
B='/home/ubuntu/ngsolve_fast_98mag_roi36_20261107'
utc=datetime.datetime.now(datetime.timezone.utc).isoformat()
old=P/'artifacts/lambda104_z38_xy15_h100_20261104'
src=(old/'remote_install_isolated.py').read_text()
src=src.replace('/home/ubuntu/ngsolve_fast_104_z38_xy15_h100_20261104',B).replace('Approved outer5 depth104 ROI38 15x15x3 H100 magnet optimization','User-approved 98-magnet depth70 ROI36 27-angle optimization on 192.222.53.15')
(R/'source/remote_install_isolated.py').write_text(src,encoding='utf8')
prefix=['ssh','-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile='+str(R/'source/host_key_candidate.pub').replace('\\','/'),'-o','HostKeyAlgorithms=ssh-ed25519','-o','KexAlgorithms=curve25519-sha256','-o','ConnectTimeout=15','-o','ForwardAgent=no','-o','ClearAllForwardings=yes','-o','UpdateHostKeys=no','-i','C:/Users/shiro/.ssh/Deer_GPU.pem','ubuntu@192.222.53.15']
(R/'source/ssh_public_parameters.json').write_text(json.dumps({'argv_prefix':prefix,'fingerprint':'SHA256:UpNORXgzTIn+dVw+LlfJLOtd1PfTtfK3uLcq8RXY8QU','user_confirmed':True},indent=2)+'\n')
(R/'source/remote_exec.py').write_text((old/'remote_python.py').read_text(),encoding='utf8')
inventory=dict(confirmed_utc='2026-11-07T07:15:43+00:00',host='192.222.53.15',user='ubuntu',hostname='192-222-53-15',GPU='NVIDIA H100 80GB HBM3',GPU_count=1,VRAM_MiB=81559,driver='580.105.08',CPU_logical=26,CPU_physical=13,RAM_GiB=221,RAM_available_GiB=218,OS='Ubuntu 22.04',system_Python='3.10.12',system_CUDA='12.8',cuInit_return=0,CUDA_devices=1,other_compute_jobs=0,shared_folder_empty=True,host_identity_verified=True)
(R/'source/remote_inventory.json').write_text(json.dumps(inventory,indent=2)+'\n')
cfg=json.loads((R/'config/experiment.json').read_text())
cfg['target_environment'].update(GPU=inventory['GPU'],host_identity_verified=True)
cfg.update(CPU_thread_selection_pending=False,status='isolated_environment_preparation',remote_deployment_ready=False)
cfg['CPU_benchmark_scope']='4 NGSolve threads on 26 logical/13 physical CPUs, one worker and BLAS1; existing validated CPU4 numerical path, not a new-server speedup benchmark.'
(R/'config/experiment.json').write_text(json.dumps(cfg,indent=2)+'\n')
policy=dict(passed=True,completed=True,selected_threads=4,workers=1,BLAS_threads=1,smoke_threads=1,utc=utc,hardware=inventory,scope=cfg['CPU_benchmark_scope'],does_not_certify_FEM_accuracy=True)
(R/'validation/runtime_policy.json').write_text(json.dumps(policy,indent=2)+'\n')
state=json.loads((R/'status_preparation.json').read_text())
state.update(utc=utc,stage='isolated_environment_preparation',host_identity_verified=True,authentication_attempted=True,authentication_succeeded=True,transfer_executed=False,optimization_started=False,runtime_GPU_unverified=False,CUDA_driver_initialization_passed=True,blocker=None)
(R/'status_preparation.json').write_text(json.dumps(state,indent=2)+'\n')
wrapper='''#!/usr/bin/env bash
set -euo pipefail
RUN_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BASE="__BASE__"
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
'''.replace('__BASE__',B)
(R/'remote_python.sh').write_text(wrapper,encoding='utf8',newline='\n')
print(json.dumps({'local_setup_complete':True,'run':str(R),'remote_base':B,'network_actions':0}))
