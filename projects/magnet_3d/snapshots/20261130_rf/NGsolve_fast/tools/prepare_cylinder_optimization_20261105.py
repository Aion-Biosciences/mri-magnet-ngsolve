"""Populate a manage.py-prepared, unique run from the validated cylinder code."""
from pathlib import Path
import json, shutil, hashlib, datetime

P=Path(__file__).resolve().parents[1]
S=P/'runs/validate_cylinder16_depth62_roi40_20261105_v1'
R=P/'runs/opt_cylinder16_depth62_roi40_20261105_v1'
assert R.parent.resolve()==(P/'runs').resolve() and (R/'prepared.json').is_file()
assert not (R/'source/cylinder_provenance.json').exists()
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,x:p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
snapshot=R/'source/preparation_template';snapshot.mkdir(parents=True,exist_ok=False)
records=[]
for name in ('code','config','inputs_2d'):
    target=(R/name).resolve()
    assert target.parent==R.resolve()
    if target.exists():shutil.move(str(target),str(snapshot/name))
    shutil.copytree(S/name,R/name,ignore=shutil.ignore_patterns('__pycache__'))
    for source in (S/name).rglob('*'):
        if source.is_file() and '__pycache__' not in source.parts:
            dest=R/source.relative_to(S)
            assert sha(source)==sha(dest)
            records.append(dict(path=source.relative_to(S).as_posix(),sha256=sha(source)))
for name in ('fixed_mesh.vol','fixed_geometry.brep','outer_mesh.vol','outer_geometry.brep'):
    shutil.copy2(S/'results'/name,R/'results'/name)
    assert sha(S/'results'/name)==sha(R/'results'/name)
    records.append(dict(path='results/'+name,sha256=sha(R/'results'/name)))
(R/'validation/prior_initial_checks').mkdir()
for source in (S/'validation').glob('*.json'):
    shutil.copy2(source,R/'validation/prior_initial_checks'/source.name)
shutil.copy2(S/'validation/fixed_mesh_contract.json',R/'validation/fixed_mesh_contract.json')
for name in ('result.json','case3d.json','adjoint.json'):
    source=S/'results/initial_gpu_p4'/name
    if source.exists():shutil.copy2(source,R/'source'/('initial_'+name))
shutil.copy2(S/'validation/initial_adjoint.json',R/'source/initial_adjoint_reference.json')
shutil.copy2(S/'linux_python.sh',R/'linux_python.sh')
spec=read(S/'config/experiment.json')
spec.update(status='optimization_authorized',optimization_authorized=True,max_accepted_iterations=30,
            optimizer='SLSQP',initial_variables=[3.141592653589793]*5+[1.]*5,
            bounds=[[0.,6.283185307179586]]*5+[[0.,1.]]*5,
            angle_bounds_note='One full period; no direction restriction. Angles measured from +x toward +z on left.',
            objective_scaling='J divided by verified initial J (constant scaling, physical objective unchanged)',
            mean_constraint_scaling='mean_T / 0.028 - 1 >= 0',SLSQP_ftol=1e-9,
            max_field_evaluations=200,initial_validation_source=S.name,CPU_fallback_allowed=False)
write(R/'config/experiment.json',spec)
model=read(R/'config/model_spec.json');model.update(optimization_authorized=True,stage='optimization')
write(R/'config/model_spec.json',model)
# Only metadata changes; build() geometry/material/ROI/objective remain identical.
cp=R/'code/cylinder_design.py';text=cp.read_text(encoding='utf8')
old="authorization=dict(stage='implementation_and_validation_only',optimization_iterations=0)"
assert old in text
cp.write_text(text.replace(old,"authorization=dict(stage='optimization_authorized',maximum_iterations=30)"),encoding='utf8')
prepared=read(R/'prepared.json');prepared.update(case='fixed_cylinder16',source_run=S.name,optimization_authorized=True)
write(R/'prepared.json',prepared)
write(R/'source/cylinder_provenance.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_run=str(S),files=records,
    user_request='円柱型磁石を含めたモデルの最適化計算を開始してください。',
    preserved_geometry_and_physics=True,new_source_code_policy='All edits confined to this prepared run; original validation run unchanged',
    prior_field_and_gradient_validation='Reused from source validation; initial point will be independently reproduced before SLSQP'))
print(json.dumps(dict(run=str(R),copied_files=len(records),max_iterations=30,variables=10)))
