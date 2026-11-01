"""Prepare one isolated authorized 30-angle / 62-mm run; never solve."""
import ast,copy,hashlib,json,shutil,sys
from pathlib import Path
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent
name='opt_outer3_depth62_z36_20261101_v1';R=P/'runs'/name
old=P/'runs/opt_shift3mm_depth60_z36_20261101_v1'
read=lambda p:json.loads(p.read_text())
def write(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
assert not R.exists()
assert read(old/'independent_checks/results.json')['accepted']
snapshot=D/'previous_designs_before.json'
if not snapshot.exists():
 refs=read(old/'validation/previous_designs_before.json')
 for base in [P/'shift3mm_z36_depth_sweep_design',*[P/'runs'/f'opt_shift3mm_depth{d}_z36_20261101_v1' for d in (60,80,100)]]:
  refs.update({f.relative_to(P).as_posix():sha(f) for f in base.rglob('*') if f.is_file()})
 write(snapshot,refs)
sys.path.insert(0,str(P/'tools'))
from prepare_setup_optimization import prepare,DEFAULT_ENV
prepare(name,old.name,'gpu-assembly',DEFAULT_ENV,'gpu-assembly')
shutil.copy2(old/'code/run_optimize_cpu.py',R/'code/run_optimize_cpu.py')
shutil.copy2(R/'validation/code_manifest.json',R/'validation/inherited_code_manifest.json')
best=read(old/'results/selected_candidate.json');cold=read(old/'results/endpoint_cold/endpoint.json')
assert best['angles_rad']==cold['angles_rad']
x=best['angles_rad'][:27]+[best['angles_rad'][-1]]*3
t=read(old/'config/geometry_template.json')
t['physical_depth_mm']=62.
t['segmentation']=dict(inner_count=5,inner_length_mm=11.2,inner_gap_mm=1.5,outer_count_per_side=3,outer_length_mm=20.,outer_gap_mm=1.,outer_angles_independent=True)
t['yoke_connection']='single connected solid; vertex-linear loft only across each 1 mm outer gap'
t['angles']['independent_variables']=30
t['angles']['mode']='inner rigid body+magnetization; outer body+magnetization+position+local yoke profile coupled'
t['depth_note']='All solids span y=-31..31 mm; inner 5x11.2+4x1.5; outer each side 3x20+2x1; volume ellipsoid ROI'
t['ROI']['allowed_shapes']=['ellipsoid']
t['ROI'].pop('slope_weight',None);t['ROI'].pop('quadrature',None)
t['initialization']=dict(source_run=old.name,source_file='results/selected_candidate.json',change='same inner27 angles; previous outer angle cloned three times')
t['numerics']=dict(order=4,nonlinear_relative_residual=1e-12,extent_mm=480,scale=1.3,threads=8)
write(R/'config/geometry_template.json',t)
spec=read(old/'config/experiment.json')
spec.update(initial_x_rad=x,initial_J=None,initial_mean_mT=None,resume_from_best=False,continuation_phase=1,
 depth_mm=62.,physical_depth_mm=62.,variable_count=30,magnet_count=96,max_accepted_iterations=30,total_iteration_budget=30,
 initial_design_source=str(old.relative_to(P)/'results/selected_candidate.json'),
 initial_mapping='Own depth60 z36 final inner27; outer common angle cloned for front,center,back',
 changed_physics=['depth62; inner11.2x5+1.5x4; outer20 cubes3 per side+1mm gaps; outer three independent angles; one yoke with gap lofts'],
 initial_field_reused_without_resolve=False,objective_weight_pending_initial_evaluation=False,
 angle_bounds_rad=spec['angle_bounds_rad'][:27]+[spec['angle_bounds_rad'][-1]]*3,optimization_authorized=True)
for k in ('slope_weight','depth_sweep_mm','source_2d_case'):spec.pop(k,None)
write(R/'config/experiment.json',spec)
shutil.copy2(old/'results/selected_candidate.json',R/'source/initial_depth60_z36.json')
shutil.copy2(snapshot,R/'validation/previous_designs_before.json')
write(R/'validation/initial_mapping.json',dict(source_run=old.name,source_candidate_folder=best['source_folder'],source_independent_checks_accepted=True,
 source_selected_sha256=sha(old/'results/selected_candidate.json'),initial_angles_rad=x,initial_angle_repair=False,
 old_depth_mm=60,new_depth_mm=62,ROI_center_xyz_mm=[0,0,36],full_ROI_dimensions_xyz_mm=[15,10,3]))
write(R/'validation/segmented_configuration.json',dict(source_run=old.name,depth_mm=62.,variables=30,magnet_count=96,original_bounds_preserved=True,diagnostic_library_reused_unchanged=True))
for f in ('run_study.py','validate_gradient.py','finalize.py','render_geometry.py','report_run.py','complete_local.py','check_job_completion.py','runtime_status.py','execute_condition.py','seal_best_after_failure.py','diagnose_saved_matrix.py'):
 src=P/'shift3mm_z36_depth_sweep_design'/f;dst=D/f
 assert not dst.exists();shutil.copy2(src,dst)
print(json.dumps(dict(prepared=name,initial_variables=len(x),initial_main_deg=cold['angles_rad'][-1]*180/3.141592653589793)))
