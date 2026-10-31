"""Prepare/configure a unique managed sweep run without launching any solve."""
import argparse,ast,copy,hashlib,json,shutil,sys
from pathlib import Path
import numpy as np
p=argparse.ArgumentParser();p.add_argument('--depth',type=int,choices=[60,80,100],required=True);a=p.parse_args()
P=Path(__file__).resolve().parents[1];old=P/'runs/opt_segment5_depth80_z40_20261031_v1'
name=f'opt_shift3mm_depth{a.depth}_z40_20261031_v1';R=P/'runs'/name
sys.path.insert(0,str(P/'tools'))
from prepare_setup_optimization import prepare,DEFAULT_ENV
assert not R.exists()
prepare(name,old.name,'gpu-assembly',DEFAULT_ENV,'gpu-assembly')
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n',encoding='utf8')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
shutil.copy2(R/'validation/code_manifest.json',R/'validation/inherited_code_manifest.json')
shutil.copy2(old/'code/run_optimize_cpu.py',R/'code/run_optimize_cpu.py')
shutil.copy2(Path(__file__).with_name('design3d.py'),R/'code/design3d.py')
t=read(old/'config/geometry_template.json');original=copy.deepcopy(t)
ids=[i for i,size in enumerate(t['geometry_mm']['inner_sizes_mm']) if size==3]
assert ids==[2,3,8,9,14,15]
before=[t['geometry_mm']['inner_centers_xz_mm'][i][:] for i in ids]
for i in ids:t['geometry_mm']['inner_centers_xz_mm'][i][1]+=2.
t['physical_depth_mm']=float(a.depth)
t['fixed_position_change']=dict(parent_ids_0based=ids,shift_xyz_mm=[0,0,2],position_optimization=False)
write(R/'config/geometry_template.json',t)
best=read(old/'results/selected_candidate.json');assert read(old/'independent_checks/results.json')['accepted']
spec=read(old/'config/experiment.json')
spec.update(initial_x_rad=best['angles_rad'],initial_J=None,initial_mean_mT=None,resume_from_best=False,
 continuation_phase=1,max_accepted_iterations=30,total_iteration_budget=30,
 initial_design_source=str(old.relative_to(P)/'results/selected_candidate.json'),
 initial_mapping='Same validated z40 final28 angles in all depths; position shift fixed, no angle repair unless separately documented',
 changed_physics=[f'All solid depths{a.depth}mm; five inner slabs',( 'Only3x3 inner centers +z2mm')],
 inherited_physics=['ROI full15x10x3 center0,0,40mm','lambda4.562227340614752e-5 and all tolerances/bounds/material laws/constraints'],
 objective_weight_pending_initial_evaluation=False,ROI_center_z_mm=40.,depth_sweep_mm=a.depth)
write(R/'config/experiment.json',spec)
sys.path.insert(0,str(R/'code'))
from design3d import build,valid,slab_geometry
assert valid(t,best['angles_rad']), 'Moved initial geometry infeasible: diagnose before angle repair or solve'
c=build(t,best['angles_rad']);depth,length,slabs=slab_geometry(t)
assert len(c['magnets'])==92 and c['layout']['minimum_inner_clearance_mm']>=.5-1e-8
for f in (R/'code').glob('*.py'):ast.parse(f.read_text(encoding='utf8'))
snapshot=Path(__file__).with_name('previous_designs_before.json')
if not snapshot.exists():
 refs=read(old/'validation/previous_designs_before.json')
 for base in (old,P/'segmented5_depth80_z40_design'):
  refs.update({f.relative_to(P).as_posix():sha(f) for f in base.rglob('*') if f.is_file()})
 write(snapshot,refs)
shutil.copy2(snapshot,R/'validation/previous_designs_before.json')
write(R/'validation/segmented_configuration.json',dict(source_run=old.name,depth_mm=depth,variables=28,magnet_count=92,
 initial_angles_rad=best['angles_rad'],original_bounds_preserved=True,diagnostic_library_reused_unchanged=True))
write(R/'validation/initial_mapping.json',dict(rule=spec['initial_mapping'],parent_ids_0based=ids,parent_ids_1based=[i+1 for i in ids],
 moved_piece_count=30,old_centers_xz_mm=before,new_centers_xz_mm=[t['geometry_mm']['inner_centers_xz_mm'][i] for i in ids],
 fixed_displacement_mm=[0,0,2],other_centers_unchanged=True,initial_angle_repair=False,initial_angles_exactly_shared=True,
 old_depth_mm=80,new_depth_mm=depth,segment_length_mm=length,intervals_mm=slabs,
 inner_volume_mm3=354*(depth-4),outer_volume_mm3=800*depth,minimum_gap_mm=c['layout']['minimum_inner_clearance_mm']))
write(R/'validation/code_manifest.json',{f.relative_to(R).as_posix():sha(f) for f in (R/'code').iterdir() if f.is_file()})
print(json.dumps(dict(run=name,depth_mm=depth,segment_length_mm=length,minimum_gap_mm=c['layout']['minimum_inner_clearance_mm'],same_initial_angles=True)))
