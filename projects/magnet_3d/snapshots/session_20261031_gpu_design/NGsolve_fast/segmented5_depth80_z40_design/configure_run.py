"""Configure a managed copy of the verified depth80 z35 implementation."""
import argparse,ast,json,hashlib,shutil
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('name');a=p.parse_args()
P=Path(__file__).resolve().parents[1];R=P/'runs'/a.name
previous=P/'runs/opt_segment5_depth80_20261031_v1'
assert R.parent==P/'runs' and (R/'prepared.json').exists()
marker=R/'validation/segmented_configuration.json';assert not marker.exists()
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n',encoding='utf8')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
 return h.hexdigest()
shutil.copy2(R/'validation/code_manifest.json',R/'validation/inherited_code_manifest.json')
# prepare_setup deliberately supplies the original CPU optimizer; restore
# the validated 28-variable driver rather than repeating old text overlays.
shutil.copy2(previous/'code/run_optimize_cpu.py',R/'code/run_optimize_cpu.py')
for name in ('design3d.py','roi_objective.py','gpu_coarse.cpp','gpu_coarse.py'):
 shutil.copy2(Path(__file__).parent/name,R/'code'/name)
worker=R/'code/evaluate_gpu_candidate.py';content=worker.read_text()
assert content.count('B(mesh(0,0,.035))')==1
worker.write_text(content.replace('B(mesh(0,0,.035))',"B(mesh(*(np.asarray(cfg['ROI']['center_xyz_mm'])*.001)))"))
best=read(previous/'results/selected_candidate.json')
assert read(previous/'independent_checks/results.json')['accepted']
spec=read(previous/'config/experiment.json')
spec.update(initial_x_rad=best['angles_rad'],initial_J=None,initial_mean_mT=None,
 resume_from_best=False,continuation_phase=1,max_accepted_iterations=30,total_iteration_budget=30,
 initial_design_source='runs/opt_segment5_depth80_20261031_v1/results/selected_candidate.json',
 initial_mapping='Exact28 angles from independently validated depth80 z35 trial27; only ROI center moves z35 to z40',
 changed_physics=['ROI center moves from (0,0,35) to (0,0,40) mm; same15x10x3mm volume ellipsoid'],
 inherited_physics=['depth80 five-segment geometry,92 magnets,28 variables','fixed lambda4.562227340614752e-5','same material laws,bounds,hard constraints and numerical tolerances'],
 objective_weight_pending_initial_evaluation=False,ROI_center_z_mm=40.)
write(R/'config/experiment.json',spec)
t=read(previous/'config/geometry_template.json')
assert t['ROI']['center_xyz_mm']==[0.,0.,35.] and t['ROI']['center_mm']==[0.,35.]
t['ROI']['center_xyz_mm']=[0.,0.,40.];t['ROI']['center_mm']=[0.,40.]
write(R/'config/geometry_template.json',t)
for f in (R/'code').glob('*.py'):ast.parse(f.read_text(encoding='utf8'))
write(marker,dict(source_run='opt_segment5_depth80_20261031_v1',acceleration_lineage='reuse_accel_20261030_v1',
 initial_angles_rad=best['angles_rad'],ROI_center_xyz_mm=[0,0,40],depth_mm=80,variables=28,magnet_count=92,
 original_bounds_preserved=True,new_solves=0,diagnostic_build_pending=True))
bases=(previous,P/'segmented5_depth80_design',P/'runs/opt_segment5_ellipsoid_20261031_v1',P/'segmented5_design',P/'runs/opt_segment3_ellipsoid_20261031_v1',P/'segmented_design')
write(R/'validation/previous_designs_before.json',{f.relative_to(P).as_posix():sha(f) for base in bases for f in base.rglob('*') if f.is_file()})
write(R/'validation/initial_mapping.json',dict(rule=spec['initial_mapping'],old_ROI_center_xyz_mm=[0,0,35],new_ROI_center_xyz_mm=[0,0,40],
 old_depth_mm=80,new_depth_mm=80,inner_volume_mm3=26904,outer_volume_mm3=64000,
 magnet_volume_changed=False,initial_geometry_changed=False))
write(R/'validation/code_manifest.json',{f.relative_to(R).as_posix():sha(f) for f in (R/'code').iterdir() if f.is_file()})
print(json.dumps(dict(run=str(R),ROI_center_xyz_mm=[0,0,40],previous_files_preserved=True,new_solves=0)))
