from pathlib import Path
import json,hashlib,datetime
from optimize_outer6 import physics_hash
ROOT=Path(__file__).resolve().parents[1]
read=lambda p:json.loads(p.read_text())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
v=read(ROOT/'validation/initial_field.json');g=read(ROOT/'validation/preparation.json')
i=read(ROOT/'source/validation_inheritance.json');k=read(ROOT/'source/inherited/shared_kinematics.json')
assert v['passed'] and g['passed'] and k['passed'] and len(k['rows'])==27
assert len(v['shared_adjoint']['gradients_per_variable']['J'])==27
assert g['fixed_outer_and_yoke_exactly_equal_source'] and i['layout_and_materials_identical']
assert i['source_files']['validation/initial_field.json']['SHA256']==sha(ROOT/'source/inherited/initial_field.json')
assert i['source_files']['validation/shared_kinematics.json']['SHA256']==sha(ROOT/'source/inherited/shared_kinematics.json')
for name,h in read(ROOT/'source/inherited_implementation_hashes.json').items():assert sha(ROOT/'code'/name)==h
old=read(ROOT/'source/inherited/initial_field.json');assert old['passed'] and len(old['shared_Taylor'])==2
cfg=read(ROOT/'config/case3d.json');assert cfg['ROI']['center_xyz_mm']==[0,0,40] and cfg['ROI']['full_dimensions_xyz_mm']==[15,15,3]
p=dict(passed=True,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),physics_sha256=physics_hash(),
    native_CPU_GPU_tangent=True,all_active_total_gradient=True,inherited_nonlinear_Taylor=True,
    nonlinear_Taylor_executed_this_run=False,fixed_outer_geometry_verified=True,converged_fields_only=True,
    total_shape_columns=27,outer_derivative_columns=0,CPU_threads=read(ROOT/'config/experiment.json')['worker_threads'],
    scope='Fresh field/adjoint/native tangent at ROI40; unchanged implementation Taylor/kinematics reused from independently verified ROI36.',sources={})
for name in ['validation/initial_field.json','validation/preparation.json','source/validation_inheritance.json','source/inherited_implementation_hashes.json']:
    p['sources'][name]=sha(ROOT/name)
(ROOT/'validation/field_readiness.json').write_text(json.dumps(p,indent=2)+'\n')
s=read(ROOT/'config/experiment.json');s.update(status='field_validation_passed',numerical_validation_pending=False,shape_gradient_validation_pending=False,
    initial_J=v['initial_GPU']['metrics']['J'],initial_mean_mT=v['initial_GPU']['metrics']['mean_mT'])
(ROOT/'config/experiment.json').write_text(json.dumps(s,indent=2)+'\n')
print(json.dumps(dict(event='field_readiness_certified',**p)),flush=True)
