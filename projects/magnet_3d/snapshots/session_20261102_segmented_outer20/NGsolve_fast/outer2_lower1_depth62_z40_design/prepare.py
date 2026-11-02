"""Unique authorized z40 run; same initial angles and unchanged physics otherwise."""
import ast, hashlib, json, shutil, sys, time
from datetime import datetime, timezone
from pathlib import Path
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent
OLD='opt_outer2_lower1_depth62_z50_20261102_v2';NEW='opt_outer2_lower1_depth62_z40_20261102_v1'
S=P/'runs'/OLD;R=P/'runs'/NEW;SD=P/'outer2_lower1_depth62_z50_boundary_design'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):
 p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
utc=lambda:datetime.now(timezone.utc).isoformat()
started=utc();start=time.perf_counter();assert not R.exists()
for n,h in read(S/'validation/code_manifest.json').items():assert sha(S/n)==h,n
sys.path.insert(0,str(P/'tools'))
from prepare_setup_optimization import prepare,DEFAULT_ENV
prepare(NEW,OLD,'gpu-assembly',DEFAULT_ENV,'gpu-assembly')
shutil.copy2(S/'code/run_optimize_cpu.py',R/'code/run_optimize_cpu.py')
shutil.copytree(S/'inputs_2d',R/'inputs_2d',dirs_exist_ok=True)
shutil.copy2(S/'source/initial_depth60_z36_validated.json',R/'source/initial_depth60_z36_validated.json')
t=read(S/'config/geometry_template.json');spec=read(S/'config/experiment.json')
t['status']='AUTHORIZED_LOWER_ROW_MINUS1_OUTER2_SLIT_DEPTH62_ROI_Z40'
t['ROI']['center_mm']=[0.,40.];t['ROI']['center_xyz_mm']=[0.,0.,40.]
t['ROI']['height_reference'].update(absolute_center_z_mm=40.,distance_mm=40.)
spec.update(ROI_center_z_mm=40.,initial_J=None,initial_mean_mT=None,resume_from_best=False,
 max_accepted_iterations=30,prior_optimization_iterations=0,total_iteration_budget=30,
 objective_weight_pending_initial_evaluation=True,initial_field_reused_without_resolve=False,
 changed_physics=['ROI center z50 to z40 only; lowered row and reduced29 unchanged'],
 inherited_physics=['ROI full xyz15x10x3mm; center z40mm','lambda4.562227340614752e-5',
 'Same lower1/depth62/outer2 slit geometry, materials, bounds, constraints and numerical tolerances'],
 initial_mapping='Same original depth60/z36 validated inner27 and duplicated13.392341459150723deg outer pair/center; latest z50 candidate not used')
for k in ('recovery_source_run','recovery_reason'):spec.pop(k,None)
write(R/'config/geometry_template.json',t);write(R/'config/experiment.json',spec)
mapping=read(S/'validation/initial_mapping.json');mapping.update(ROI_center_xyz_mm=[0,0,40],previous_z50_final_not_used=True,initial_angles_rad=spec['initial_x_rad'])
write(R/'validation/initial_mapping.json',mapping)
for n in ('segmented_configuration.json','reused_geometry_cases.json'):
 shutil.copy2(S/'validation'/n,R/'validation'/n)
scope=read(S/'validation/slit_scope.json');scope.update(previous_run=OLD,ROI_only_change=True,ROI_new_z_mm=40)
write(R/'validation/slit_scope.json',scope)
proof=read(S/'validation/boundary_recovery_regression.json')
assert proof['passed']
write(R/'validation/boundary_method_provenance.json',dict(passed=True,source_run=OLD,source_sha256=sha(S/'validation/boundary_recovery_regression.json'),
 scope='Reuse method regression only. Current ROI boundary derivatives still undergo independent remeshing and 3% h/h2 consistency for every active boundary column.',
 implementation_hashes={n:sha(R/'code'/n) for n in ('adjoint_runtime.py','evaluate_gpu_candidate.py','gpu_search.py')},prior_regression=proof))
p=R/'code/design3d.py';v=p.read_text(encoding='utf8').replace("cfg['ROI_definition']='uniform volume ellipsoid15x10x3 at z50'", "cfg['ROI_definition']='uniform volume ellipsoid15x10x3 at z'+str(template['ROI']['center_xyz_mm'][2])")
p.write_text(v,encoding='utf8')
skip={'build_report.py','prepare.py','prepare_recovery.py','validate_recovery.py','verify_reuse_roundoff.py'}
for p in SD.glob('*.py'):
 if p.name in skip:continue
 v=p.read_text(encoding='utf8').replace(OLD,NEW).replace(SD.name,D.name)
 for a,b in [('ROI z50','ROI z40'),('ROI at z=50','ROI at z=40'),('ROI center50','ROI center40'),('at z50','at z40'),('z=50 mm','z=40 mm'),('z - 50','z - 40'),('[0,0,50]','[0,0,40]'),('[0.,0.,50.]','[0.,0.,40.]'),('(0,50)','(0,40)'),('Z=50.','Z=40.'),('np.array([.050])','np.array([.040])'),('maxz<48.5','maxz<38.5')]:v=v.replace(a,b)
 if p.name=='validate_static.py':
  v=v[:v.index("timing=read(R/'task_timing.json')")]+"print(json.dumps(report))\n"
 if p.name=='run_study.py':v=v.replace("boundary_recovery_regression.json","boundary_method_provenance.json")
 if p.name=='report_run.py':
  a=v.index('reuse_checks=[];accepted_roundoff=[]');b=v.index('\naudit=dict(',a)
  v=v[:a]+"""reuse_checks=[];accepted_roundoff=[]
for name in ('mesh.vol','potential.sol'):
 equal=sha(R/'initial_evaluation/results/field'/name)==sha(R/'baseline/results/field'/name)
 reuse_checks.append(dict(file=name,hash_equal=equal))
 if not equal:issues.append('baseline_field_reuse:'+name)
assert read(R/'initial_evaluation/config/case3d.json')==read(R/'baseline/config/case3d.json')
write(R/'validation/reused_field_audit.json',dict(passed=not issues,checks=reuse_checks,scope='Same-run initial field reused only for identical baseline; no prior run fields copied',numerical_solver_or_symmetry_tolerances_changed=False))
"""+v[b:]
 ast.parse(v);(D/p.name).write_text(v,encoding='utf8')
for p in (R/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
write(R/'validation/code_manifest.json',{p.relative_to(R).as_posix():sha(p) for p in (R/'code').iterdir() if p.is_file()})
write(R/'validation/previous_designs_before.json',{p.relative_to(P).as_posix():sha(p) for root in (S/'code',S/'config',S/'output',SD) for p in root.rglob('*') if p.is_file()})
write(R/'task_timing.json',dict(task_started_utc=started,preparation_finished_utc=utc(),preparation_script_s=time.perf_counter()-start,stages=[],scope='First unique-run preparation through final delivery; Windows host wall times; earlier instruction reading is not precisely timed'))
write(R/'validation/ROI_only_change.json',dict(source_run=OLD,source_initial_angles_sha256=sha(S/'source/initial_depth60_z36_validated.json'),old_center_z_mm=50,new_center_z_mm=40,same_original_initial_angles=spec['initial_x_rad']==read(S/'config/experiment.json')['initial_x_rad'],fresh_initial_field_required=True,prior_final_not_used=True))
print(json.dumps(dict(run=NEW,initial_variables=29,ROI_center_mm=[0,0,40],maximum_iterations=30,started_utc=started,new_solves=0)))
