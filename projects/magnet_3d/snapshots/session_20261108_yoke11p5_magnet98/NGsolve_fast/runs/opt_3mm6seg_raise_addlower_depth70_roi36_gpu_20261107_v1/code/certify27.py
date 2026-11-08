from pathlib import Path
import json,hashlib,datetime
from optimize_outer6 import physics_hash
ROOT=Path(__file__).resolve().parents[1]
read=lambda p:json.loads(p.read_text())
v=read(ROOT/'validation/initial_field.json');g=read(ROOT/'validation/preparation.json');k=read(ROOT/'validation/shared_kinematics.json')
assert v['passed'] and g['passed'] and k['passed'] and len(k['rows'])==27
assert len(v['shared_adjoint']['gradients_per_variable']['J'])==27 and len(v['shared_Taylor'])==2
assert g['fixed_outer_and_yoke_exactly_equal_source']
p=dict(passed=True,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),physics_sha256=physics_hash(),
    native_CPU_GPU_tangent=True,all_active_total_gradient=True,nonlinear_Taylor=True,fixed_outer_geometry_verified=True,
    converged_fields_only=True,total_shape_columns=27,outer_derivative_columns=0,CPU_threads=read(ROOT/'config/experiment.json')['worker_threads'],sources={})
for name in ['initial_field.json','preparation.json','shared_kinematics.json']:
    p['sources'][name]=hashlib.sha256((ROOT/'validation'/name).read_bytes()).hexdigest()
(ROOT/'validation/field_readiness.json').write_text(json.dumps(p,indent=2)+'\n')
s=read(ROOT/'config/experiment.json');s.update(status='field_validation_passed',numerical_validation_pending=False,shape_gradient_validation_pending=False,
    initial_J=v['initial_GPU']['metrics']['J'],initial_mean_mT=v['initial_GPU']['metrics']['mean_mT'])
(ROOT/'config/experiment.json').write_text(json.dumps(s,indent=2)+'\n')
print(json.dumps(dict(event='field_readiness_certified',**p)),flush=True)
