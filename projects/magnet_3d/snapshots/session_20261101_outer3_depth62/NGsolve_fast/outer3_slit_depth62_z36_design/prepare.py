"""Prepare the authorized bottom-connected slit study; no meshes or fields."""
import hashlib,json,shutil,sys
from pathlib import Path
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent
old=P/'runs/opt_outer3_depth62_z36_20261101_v2'
R=P/'runs/opt_outer3_slit_depth62_z36_20261101_v1'
oldD=P/'outer3_depth62_z36_design_v2'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
assert read(old/'validation/user_stop_for_slit.json')['remaining_matching_processes']==[]
assert not R.exists()
sys.path.insert(0,str(P/'tools'))
from prepare_setup_optimization import prepare,DEFAULT_ENV
prepare(R.name,old.name,'gpu-assembly',DEFAULT_ENV,'gpu-assembly')
shutil.copy2(old/'code/run_optimize_cpu.py',R/'code/run_optimize_cpu.py')
shutil.copy2(R/'validation/code_manifest.json',R/'validation/inherited_code_manifest.json')
for name in ('geometry_template.json','experiment.json'):
 v=read(old/'config'/name)
 if name=='experiment.json':
  v.update(initial_J=None,initial_mean_mT=None,resume_from_best=False)
  v['changed_physics']=['Previous authorized depth62/96magnets/30angles unchanged; localized 1mm outer-gap slits retain a 3mm continuous bottom and full-height central yoke.']
 else:
  v['yoke_connection']='Bottom-connected localized outer-gap slits; flat floor z=-9mm, bottom z=-12mm. Central yoke unchanged; slit inner edges follow adjacent contact inner edges.'
  v['slit']=dict(width_mm=1.,y_intervals_mm=[[-11.,-10.],[10.,11.]],floor_z_mm=-9.,bottom_z_mm=-12.,bottom_thickness_mm=3.,
    transverse_scope='Only outer chamfer footprints: abs(x)>=xi(y), xi=40-20*cos(alpha) at each neighboring contact; linear xi between the two ends.',
    angle_dependent_footprint=True,central_flat_top_removed=False,full_depth_separation=False)
 write(R/'config'/name,v)
for name in ('initial_mapping.json','segmented_configuration.json'):
 shutil.copy2(old/'validation'/name,R/'validation'/name)
mapping=read(R/'validation/initial_mapping.json')
assert mapping['initial_angles_rad']==read(R/'config/experiment.json')['initial_x_rad']
mapping.update(previous_v1_and_v2_best_candidates_not_used=True,new_geometry_requires_fresh_initial_field=True)
write(R/'validation/initial_mapping.json',mapping)
for name in ('run_study.py','validate_gradient.py','finalize.py','render_geometry.py','report_run.py','complete_local.py',
             'check_job_completion.py','runtime_status.py','execute_condition.py','seal_best_after_failure.py','diagnose_saved_matrix.py'):
 p=D/name
 assert not p.exists()
 s=(oldD/name).read_text(encoding='utf8').replace(old.name,R.name)
 p.write_text(s,encoding='utf8')
refs=read(old/'validation/previous_designs_before.json')
for base in (old,oldD):
 refs.update({p.relative_to(P).as_posix():sha(p) for p in base.rglob('*') if p.is_file()})
write(R/'validation/previous_designs_before.json',refs)
write(R/'validation/slit_scope.json',dict(previous_run=old.name,previous_run_preserved=True,previous_v1_invalid=True,
 old_v2_optimization_stopped_on_numerical_guard=True,old_v2_independent_outer_validation_interrupted_by_user=True,
 user_requested_bottom_connected_slit=True,initial_source_run=mapping['source_run'],initial_angles_unchanged=True,
 previous_best_candidates_not_used=True,new_field_solves=0,numerical_guard_root_cause_resolved=False))
print(json.dumps(dict(prepared=R.name,drivers=str(D),preserved_files=len(refs),initial_angles_unchanged=True,new_solves=0)))
