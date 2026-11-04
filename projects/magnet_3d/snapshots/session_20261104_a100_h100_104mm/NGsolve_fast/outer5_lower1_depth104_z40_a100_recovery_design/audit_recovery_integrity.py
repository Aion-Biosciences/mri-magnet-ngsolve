"""Read-only metadata audit after recovery; no numerical work."""
import hashlib,json
from pathlib import Path
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v2';O=R.with_name(R.name.replace('_v2','_v1'))
read=lambda p:json.loads(p.read_text(encoding='utf8'))
files=['gpu_coarse.cpp','gpu_assembly.py','gpu_assembly_ext.cpp','design3d.py','design3d_full32.py','geometry3d.py','adjoint.py','adjoint_runtime.py','roi_objective.py','material_inverse.py','accelerated_solver.py']
unchanged=[]
for n in files:
 assert (R/'code'/n).read_bytes()==(O/'code'/n).read_bytes(),n
 unchanged.append(dict(file=n,sha256=hashlib.sha256((R/'code'/n).read_bytes()).hexdigest()))
assert (R/'config/geometry_template.json').read_bytes()==(O/'config/geometry_template.json').read_bytes()
new=read(R/'config/experiment.json');old=read(O/'config/experiment.json')
for k in ('angle_bounds_rad','FD_step_deg','scale','extent','mean_floor_T','order','worker_threads','setup_backend','adjoint_setup_backend'):
 assert new[k]==old[k]
assert new['objective_scaling_reference_J']==old['initial_J']
rows=[]
for p in R.rglob('symmetry_checks.jsonl'):
 if any(x in p.parts for x in ('initial_evaluation','reproduction')):continue
 for s in p.read_text().splitlines():
  v=json.loads(s);v['source']=p.relative_to(R).as_posix();rows.append(v)
# Exactly one intentionally reproduced legacy failure lives at the run-level trace.
intentional=[q for q in rows if q['failed'] and q['source']=='diagnostics/coarse/symmetry_checks.jsonl']
production=[q for q in rows if q not in intentional]
assert len(intentional)==1
unexpected=[q for q in production if q['failed']]
out=dict(passed=not unexpected,physics_and_guard_sources_unchanged=unchanged,coarse_guard=1e-12,production_checks=len(production),production_failures=unexpected,intentional_legacy_failures=intentional,production_max_relative_asymmetry=max(q['relative_asymmetry'] for q in production),new_global_solves=0,original_library_sha256=hashlib.sha256((O/'code/libcache_bddc.so').read_bytes()).hexdigest(),recovery_library_sha256=hashlib.sha256((R/'code/libcache_bddc.so').read_bytes()).hexdigest())
(R/'validation/recovery_integrity.json').write_text(json.dumps(out,indent=2));print(json.dumps({k:v for k,v in out.items() if k not in ('physics_and_guard_sources_unchanged','intentional_legacy_failures','production_failures')}))
assert out['passed']
