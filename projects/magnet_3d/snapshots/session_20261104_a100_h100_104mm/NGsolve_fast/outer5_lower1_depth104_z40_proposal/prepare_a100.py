"""Prepare the approved calculation locally; no remote install, transfer or solve."""
import ast,hashlib,json,shutil,sys
from pathlib import Path
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent
SOURCE='opt_outer2_lower1_depth62_z40_20261102_v1';NAME='opt_outer5_lower1_depth104_z40_a100_20261103_v1'
R=P/'runs'/NAME;S=P/'runs'/SOURCE;G=P/'runs/proposal_outer5_lower1_depth104_z40_20261103_v1'
BASE='/home/ubuntu/ngsolve_fast_104_20261103';ENV=BASE+'/env';DEPS=BASE+'/deps'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
sys.path.insert(0,str(P/'tools'));from prepare_setup_optimization import prepare
prepare(NAME,SOURCE,'gpu-assembly',ENV,'gpu-assembly')
shutil.copyfile(S/'code/run_optimize_cpu.py',R/'code/run_optimize_cpu.py')
shutil.copytree(S/'inputs_2d',R/'inputs_2d',dirs_exist_ok=True)
for name in ('design3d.py','design3d_full32.py','geometry3d.py','outer_geometry.py','case_spec.py','roi_objective.py'):
 shutil.copyfile(G/'code'/name,R/'code'/name)
# These files are newly copied in this unique run only. Rebuild on the target ABI.
removed=[]
for f in list((R/'code').glob('*.so'))+list((R/'code').glob('*_build.json'))+list((R/'code').glob('*_build.log'))+[R/'code/design3d_full30.py']:
 if f.exists():
  assert f.resolve().parent==(R/'code').resolve();removed.append(f.name);f.unlink()
f=R/'code/gpu_search.py';v=f.read_text().replace("'design3d_full30.py'","'design3d_full32.py'");f.write_text(v)
t=read(G/'config/geometry_template.json');s=read(G/'config/experiment.json')
t['status']='APPROVED_OUTER5_LOWER1_SLIT_DEPTH104_ROI40_A100_PENDING_ENV_VALIDATION'
t['execution'].update(geometry_confirmed=True,ROI_height_confirmed=True,FEM_solve_authorized=True,optimization_authorized=True,user_image_review_pending=False)
s.update(optimization_authorized=True,run_stage='local_preparation_pending_environment_approval',solver_execution_blocked_pending_user_image_review=False,
 worker_threads=8,maximum_concurrent_workers=1,BLAS_threads=1,memory_before_eval_gib=32,memory_reserve_gib=24,max_worker_RSS_gib=64,evaluation_timeout_s=3600,
 numerical_preflight_required=True,initial_gradient_validation_required=True,calculation_host='ubuntu@129.213.22.169 / NVIDIA A100-SXM4-40GB',
 setup_backend='gpu-assembly',adjoint_setup_backend='gpu-assembly',linear_backend='gpu',CPU_fallback_allowed=False)
write(R/'config/geometry_template.json',t);write(R/'config/experiment.json',s)
shutil.copyfile(G/'config/case3d.json',R/'config/case3d.json')
for name in ('initial_mapping.json','geometry_proposal.json','visual_QA.json','source_unchanged.json'):
 shutil.copyfile(G/'validation'/name,R/'validation'/('proposal_'+name))
wrapper=f'''#!/usr/bin/env bash
set -euo pipefail
RUN_DIR="$(cd -- "$(dirname -- "${{BASH_SOURCE[0]}}")" && pwd)"
ENV_ROOT="${{NGSOLVE_FAST_ENV:-{ENV}}}"
export NGSOLVE_FAST_DEPS="${{NGSOLVE_FAST_DEPS:-{DEPS}}}"
SITE="$ENV_ROOT/lib/python3.11/site-packages"
CUDA_LIBS="$NGSOLVE_FAST_DEPS/nvidia/cu12/lib"
for d in "$SITE"/nvidia/*/lib "$NGSOLVE_FAST_DEPS"/nvidia/*/lib; do
  if [ -d "$d" ]; then CUDA_LIBS="$CUDA_LIBS:$d"; fi
done
export LD_LIBRARY_PATH="$ENV_ROOT/local-libs/usr/lib/x86_64-linux-gnu:$CUDA_LIBS:${{LD_LIBRARY_PATH:-}}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
export XDG_CACHE_HOME="{BASE}/cache"
exec "$ENV_ROOT/bin/python" -u -B "$@"
'''
(R/'linux_python.sh').write_text(wrapper,encoding='utf8',newline='\n')
(R/'code/run_optimize.py').write_text("from observed_search import main\nif __name__=='__main__':main()\n")
deps=dict(environment_root=ENV,dependency_root=DEPS,ngsolve_expected='6.2.2608',Python_expected='3.11.15',cudss_version='1.0.0.35',runtime='Ubuntu22.04 Lambda A100; environment not installed yet',install_performed=False,target_binaries_required=True,removed_Deer_binary_records=removed)
write(R/'validation/dependencies.json',deps)
write(R/'validation/target_environment_pending.json',dict(passed=False,required=['isolated packages approved/installed','four C++ plugins rebuilt','small p4/p5 GPU assembly/CPU parity','persistent CSR and forward-adjoint reuse checked','initial field and gradient validation'],new_solves=0))
for f in (R/'code').glob('*.py'):ast.parse(f.read_text(encoding='utf-8-sig'))
write(R/'validation/code_manifest.json',{str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (R/'code').iterdir() if p.is_file()})
print(json.dumps(dict(run=NAME,stage='local_prepared_not_executed',removed_old_binaries=removed,new_solves=0)))
