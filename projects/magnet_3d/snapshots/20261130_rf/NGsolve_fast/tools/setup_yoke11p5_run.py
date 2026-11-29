"""Prepare approved geometry in a unique run, without solving or changing evidence."""
from pathlib import Path
import ast,datetime,hashlib,json,shutil
P=Path(__file__).resolve().parents[1]
S=P/'runs/opt_seg5_shear13_add3mid_depth70_roi36_cpu4_20261107_v1'
G=P/'runs/proposal_yoke11p5_outer16_innerup0p5_depth70_roi36_20261107_v1'
R=P/'runs/opt_yoke11p5_outer16_innerup0p5_depth70_roi36_cpu4_20261107_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
assert (R/'prepared.json').exists() and not (R/'source/approved_setup.json').exists()
for d in ('code','inputs_2d'):
    shutil.copytree(S/d,R/d,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
shutil.copy2(S/'linux_python.sh',R/'linux_python.sh')
cfg=read(G/'config/proposal_case3d.json');best=read(S/'best_feasible.json')
assert best['label']=='eval_0032' and cfg['design_variables']==best['q']
write(R/'source/fixed_outer_source.json',cfg)
write(R/'source/previous_best.json',best)
write(R/'source/previous_summary.json',read(S/'output/FINAL_SUMMARY.json'))
write(R/'source/approved_proposal_geometry.json',read(G/'validation/exact_CAD.json'))
write(R/'config/initial_angles.json',dict(q=best['q'],source_run=str(S),source_evaluation=best['label'],reason='Continue from preceding selected feasible design, with approved geometry change'))
spec=read(S/'config/experiment.json')
spec.update(model='yoke11p5_outer16_innerup0p5_fixed_outer',status='awaiting_limited_field_validation',
    run_id=R.name,source_solver_run=str(S),initial_q=best['q'],numerical_validation_pending=True,shape_gradient_validation_pending=True,
    angle_bounds_note='Inner full-circle rotations; outer shape, position and Br fixed at16degrees',
    human_authorization='User approved proposal then requested optimization. Yoke thickens down1.5mm, outer fixed16deg, all inner shift up0.5mm, x/y unchanged. Initial24 angles from preceding eval_0032.',
    max_accepted_iterations=30,optimization_authorized=True,solve_authorized=True,configuration_confirmation_pending=False)
for k in ('initial_J','initial_mean_mT'):spec.pop(k,None)
write(R/'config/experiment.json',spec)
write(R/'validation/CPU_parallel_comparison.json',read(S/'validation/CPU_parallel_comparison.json'))
boot=read(S/'source/bootstrap.json');boot.update(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),source=str(S),historical_CPU_validation_reused=True)
write(R/'source/bootstrap.json',boot)
f=R/'code/model24.py';t=f.read_text(encoding='utf8')
t=t.replace('THICKNESS=10.','THICKNESS=11.5').replace('np.rad2deg(ALPHA)-13','np.rad2deg(ALPHA)-16')
a=t.index('SECTIONS=[]');b=t.index('GROUPS=',a)
t=t[:a]+"SECTIONS=copy.deepcopy(SOURCE['geometry_contract']['fixed_inner_section_groups'])\n"+t[b:]
a=t.index('    contract.update(');b=t.index('    return dict(',a)
t=t[:a]+'''    contract.update(outer_fixed=True,outer_shared_angle=False,outer_angle_deg=np.rad2deg(ALPHA),
        outer_angle_is_proposal=False,fixed_inner_section_groups=SECTIONS,
        initial_direction='Previous selected eval_0032 inner angles; outer16deg fixed',
        configuration_status='approved_for_optimization')
'''+t[b:]
f.write_text(t,encoding='utf8')
f=R/'code/prepare24.py';t=f.read_text(encoding='utf8')
t=t.replace("assert all(m['Br_xyz_T'][0]==-BR_INNER and m['Br_xyz_T'][2]==0 for m in cfg['magnets'].values() if m['material']=='N40')", "assert np.array_equal(INITIAL,np.array(SOURCE['design_variables']))\nfor n,m in cfg['magnets'].items():\n    assert np.allclose(m['Br_xyz_T'],SOURCE['magnets'][n]['Br_xyz_T'],rtol=0,atol=1e-13)")
t=t.replace("[('initial',INITIAL),('max_rotation_envelope',np.full(24,np.pi/4)),('mixed',np.linspace(-2.5,2.5,24))]", "[('initial',INITIAL)]")
t=t.replace('4.05-5/np.sqrt(2)','4.55-5/np.sqrt(2)')
f.write_text(t,encoding='utf8')
files=[]
for p in (R/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'));files.append(p.name)
for item in boot['unchanged_solver_files']:
    assert hashlib.sha256((R/'code'/item['name']).read_bytes()).hexdigest()==item['sha256']
sources=[S/'best_feasible.json',S/'output/FINAL_SUMMARY.json',G/'config/proposal_case3d.json',G/'validation/exact_CAD.json']
write(R/'source/approved_setup.json',dict(utc=boot['utc'],source_run=str(S),proposal=str(G),syntax_checked_files=files,
    active_pipeline='code/pipeline24.py',legacy_helpers='Other copied historical helpers are inactive; use only documented pipeline',
    source_hashes=[dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sources],new_solves=0))
print(json.dumps(dict(run=str(R),source=best['label'],variables=len(best['q']),syntax_files=len(files))))
