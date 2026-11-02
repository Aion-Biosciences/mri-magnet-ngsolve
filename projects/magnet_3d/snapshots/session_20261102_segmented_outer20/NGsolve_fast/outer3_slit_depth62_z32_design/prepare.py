"""Unique managed ROI-z32 run; preserve verified source and original angles."""
import ast,hashlib,json,shutil,sys,time
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent
OLD='opt_outer3_slit_depth62_z36_20261101_v1';NEW='opt_outer3_slit_depth62_z32_20261102_v1'
S=P/'runs'/OLD;R=P/'runs'/NEW;SD=P/'outer3_slit_depth62_z36_design'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(2**20),b''):h.update(b)
 return h.hexdigest()
start=time.perf_counter();utc=lambda:datetime.now(timezone.utc).isoformat()
assert not R.exists()
for n,h in read(S/'validation/code_manifest.json').items():assert sha(S/n)==h,n
sys.path.insert(0,str(P/'tools'))
from prepare_setup_optimization import prepare,DEFAULT_ENV
prepare(NEW,OLD,'gpu-assembly',DEFAULT_ENV,'gpu-assembly')
shutil.copy2(S/'code/run_optimize_cpu.py',R/'code/run_optimize_cpu.py')
shutil.copytree(S/'inputs_2d',R/'inputs_2d',dirs_exist_ok=True)
for name in ('geometry_template.json','experiment.json'):
 v=read(S/'config'/name)
 if name=='geometry_template.json':
  v['status']='AUTHORIZED_INNER27_OUTER3_SLIT_DEPTH62_ROI_Z32'
  roi=v['ROI'];roi['center_mm']=[0.,32.];roi['center_xyz_mm']=[0.,0.,32.]
  roi['height_reference'].update(absolute_center_z_mm=32.,distance_mm=32.)
 else:
  v.update(ROI_center_z_mm=32.,initial_J=None,initial_mean_mT=None,resume_from_best=False,
    objective_weight_pending_initial_evaluation=True,initial_field_reused_without_resolve=False,
    source_initial_file='source/initial_depth60_z36_validated.json')
  v['changed_physics']=['Only ROI center height:36 to32mm. Original depth60/z36 initial angles; no trial12 warm start.']
 write(R/'config'/name,v)
for n in ('initial_mapping.json','segmented_configuration.json'):
 shutil.copy2(S/'validation'/n,R/'validation'/n)
mapping=read(R/'validation/initial_mapping.json');mapping.update(previous_slit_trial12_not_used=True,ROI_center_xyz_mm=[0,0,32])
assert mapping['initial_angles_rad']==read(R/'config/experiment.json')['initial_x_rad']
write(R/'validation/initial_mapping.json',mapping)
shutil.copy2(S/'source/initial_depth60_z36_validated.json',R/'source/initial_depth60_z36_validated.json')
scripts=['run_study.py','validate_gradient.py','validate_geometry.py','audit_final_geometry.py','verify_contact_faces.py',
 'finalize.py','render_geometry.py','render_slit_detail.py','export_surface.py','report_run.py','complete_local.py',
 'check_job_completion.py','runtime_status.py','status_local.py','seal_best_after_failure.py','diagnose_saved_matrix.py','localize_failed_matrix.py']
for n in scripts:
 s=(SD/n).read_text(encoding='utf8').replace(OLD,NEW)
 s=s.replace('outer3_slit_depth62_z36_design','outer3_slit_depth62_z32_design')
 s=s.replace('ROI at z=36','ROI at z=32').replace('ROI z36','ROI z32').replace('z36 ROI15','z32 ROI15').replace('ROI center36','ROI center32')
 s=s.replace('[0,0,36]','[0,0,32]').replace('maxz<34.5','maxz<30.5').replace('np.array([.036])','np.array([.032])')
 if n=='validate_gradient.py':
  s=s.replace('directions=[np.eye(30)[j] for j in (27,28,29)]','directions=[mixed]')
  s=s.replace('for j in (6,27,28,29):','for j in (6,28):')
  s=s.replace('"""Limited validation of the new 30-angle inner5/outer3 geometry."""','"""Changed ROI: state derivative and one all30 mixed Taylor direction; geometry derivatives unchanged."""')
 if n=='validate_geometry.py':
  begin=s.index("cases=[('all_lower'");end=s.index('for label,angles in cases:',begin)
  s=s[:begin]+"rows=read(R/'validation/reused_geometry_cases.json')['cases']\ncases=[]\n"+s[end:]
  s=s.replace("[('initial',np.zeros(30)),('unequal',np.r_[np.zeros(27),.002,0,-.002])]","[('initial',np.zeros(30))]")
  s=s.replace('scope=\'Slit CAD mirror vertices,closed topology,volumes and exact interface motion; no triangulated upper transition remains.\'',"scope='Unchanged geometry extreme cases reused with hashes; new z32 mesh,slit materials and interface/ROI motion checked.'")
 ast.parse(s);(D/n).write_text(s,encoding='utf8')
prior=read(S/'validation/yoke_connection_audit.json')
write(R/'validation/reused_geometry_cases.json',dict(passed=prior['passed'],source_run=OLD,
 source_sha256=sha(S/'validation/yoke_connection_audit.json'),cases=[q for q in prior['cases'] if q['case']!='final'],
 reason='Identical geometry/CAD/motion sources and original initial angles; only ROI position changed. New ROI mesh and final geometry will be verified.'))
scope=read(S/'validation/slit_scope.json');scope.update(previous_run=OLD,ROI_only_change=True,
 ROI_old_z_mm=36,ROI_new_z_mm=32,previous_slit_best_not_used=True,initial_angles_unchanged=True)
write(R/'validation/slit_scope.json',scope)
refs={p.relative_to(P).as_posix():sha(p) for root in (S,SD) for p in root.rglob('*') if p.is_file()}
write(R/'validation/previous_designs_before.json',refs)
write(R/'validation/code_manifest.json',{p.relative_to(R).as_posix():sha(p) for p in (R/'code').iterdir() if p.is_file()})
write(R/'task_timing.json',dict(task_started_utc='2026-11-02T01:13:39+00:00',
 preparation_finished_utc=utc(),preparation_script_s=time.perf_counter()-start,stages=[],
 scope='Overall elapsed begins at first environment/config inspection; stage walls use Windows monotonic clock, include process startup and any recorded failures.'))
print(json.dumps(dict(prepared=NEW,old_files_preserved=len(refs),initial_angles_unchanged=True,ROI_center=[0,0,32],new_solves=0)))
