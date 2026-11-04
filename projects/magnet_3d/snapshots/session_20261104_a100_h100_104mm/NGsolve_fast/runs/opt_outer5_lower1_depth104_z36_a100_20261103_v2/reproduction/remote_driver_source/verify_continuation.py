"""Validate exact reuse of the previously independently checked starting state."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,sys,time
import numpy as np
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z36_a100_20261103_v2';OLD=P/'runs/opt_outer5_lower1_depth104_z36_a100_20261103_v1'
read=lambda p:json.loads(p.read_text())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
start=time.monotonic();beg=datetime.now(timezone.utc).isoformat()
sys.path.insert(0,str(R/'code'))
from design3d import build,valid
s=read(R/'config/experiment.json');t=read(R/'config/geometry_template.json');x=s['initial_x_rad']
old=read(OLD/'results/selected_candidate.json');source=Path(old['source_folder'])
checks=read(OLD/'independent_checks/results.json');cold=checks['checks']['cold']
assert checks['accepted'] and cold['accepted'] and cold['same_mesh_as_selected']
assert cold['potential_relative_error']<1e-9 and cold['ROI_component_max_error_T']<1e-10
assert old['nonlinear_residual']<1e-12 and old['mean_mT']>=28 and old['minimum_gap_mm']>=.5
assert x==old['angles_rad'] and valid(t,x)
cfg=build(t,x,s['mean_floor_T']);previous=read(source/'config/case3d.json')
for key in ('layout','magnets','mur','steel','objective','mean_floor_T','angles_rad','segment_variables','outer_variables','geometry_guard','angle_reduction','ROI'):
 assert cfg[key]==previous[key],key
prior=read(OLD/'config/experiment.json')
for key in ('mean_floor_T','ROI_center_z_mm','angle_bounds_rad','order','scale','extent','FD_step_deg','objective_scaling_reference_J','setup_backend','adjoint_setup_backend','linear_backend','CPU_fallback_allowed','worker_threads'):
 assert s[key]==prior[key],key
for f in (R/'code').iterdir():
 if f.is_file():assert sha(f)==sha(OLD/'code'/f.name),f.name
for folder in ('initial_evaluation','baseline'):
 for name in ('mesh.vol','potential.sol','ROI.npz','result.json'):
  assert sha(R/folder/'results/field'/name)==sha(source/'results/field'/name),name
g=read(R/'baseline/gradient.json');assert g['complete'] and g['angles_rad']==x
assert sha(R/'baseline/gradient.json')==sha(source/'gradient.json')
assert g['base_nonlinear_residual']<1e-12
for row in g.get('boundary_fd_validation',[]):
 for val in row['derivatives'].values():assert val['relative_step_difference']<.03
assert read(OLD/'validation/a100_preflight.json')['passed'] and read(OLD/'validation/initial_gradient_validation.json')['passed']
common=dict(passed=True,utc=datetime.now(timezone.utc).isoformat(),validation_reused=True,new_FEM_solves=0,
 source_run=OLD.name,source_evaluation=source.name,reason='Exactly identical geometry, ROI, physical objective, native/source code and environment. Prior independent final cold/p5/outer/ROI validation and selected-point completed gradient reused; no new Taylor test claimed.',
 selected_source_sha256=sha(OLD/'results/selected_candidate.json'),selected_gradient_sha256=sha(source/'gradient.json'))
accuracy=dict(common,potential_relative_error=cold['potential_relative_error'],ROI_component_max_error_T=cold['ROI_component_max_error_T'],source_file='previous independent final cold',precision='float64',CPU_fallback_allowed=False)
save(R/'validation/a100_preflight.json',accuracy)
gradient=dict(common,baseline_gradient_complete=True,boundary_fd_validation=g.get('boundary_fd_validation'),prior_Taylor_source=str(OLD/'validation/initial_gradient_validation.json'))
save(R/'validation/initial_gradient_validation.json',gradient);save(R/'validation/segmented_gradient_validation.json',gradient)
save(R/'validation/preflight_complete.json',dict(common,initial_state_and_gradient_reused=True,optimization_launched=False,wall_s=time.monotonic()-start))
save(R/'validation/preflight_timing.json',[dict(stage='verify_exact_continuation_reuse',started_utc=beg,finished_utc=datetime.now(timezone.utc).isoformat(),wall_s=time.monotonic()-start,state='passed')])
save(R/'validation/continuation_invariants.json',dict(common,physical_config_exactly_equal=True,source_code_exactly_equal=True,all30_initial_angles_equal=True,additional_major_budget=30,prior_major_iterations=30,configuration_built_without_FEM=True))
print(json.dumps(dict(stage='continuation_reuse_verified',J=old['J'],raw_RMS_ppm=old['total_RMS_ppm'],mean_mT=old['mean_mT'],gap_mm=old['minimum_gap_mm'],boundary_variables=g.get('boundary_fd_columns'),wall_s=time.monotonic()-start)),flush=True)
