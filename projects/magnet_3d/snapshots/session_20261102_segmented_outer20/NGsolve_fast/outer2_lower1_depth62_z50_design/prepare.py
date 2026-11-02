"""Prepare the authorized lower-row -1mm, ROI z50, outer-pair reduced study."""
import ast,hashlib,json,shutil,sys,time
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent
OLD='opt_outer3_slit_depth62_z32_20261102_v1';NEW='opt_outer2_lower1_depth62_z50_20261102_v1'
S=P/'runs'/OLD;R=P/'runs'/NEW;SD=P/'outer3_slit_depth62_z32_design'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
start=time.perf_counter();utc=lambda:datetime.now(timezone.utc).isoformat()
assert not R.exists()
for n,h in read(S/'validation/code_manifest.json').items():assert sha(S/n)==h,n
sys.path.insert(0,str(P/'tools'))
from prepare_setup_optimization import prepare,DEFAULT_ENV
prepare(NEW,OLD,'gpu-assembly',DEFAULT_ENV,'gpu-assembly')
shutil.copy2(S/'code/run_optimize_cpu.py',R/'code/run_optimize_cpu.py')
shutil.copytree(S/'inputs_2d',R/'inputs_2d',dirs_exist_ok=True)
t=read(S/'config/geometry_template.json');spec=read(S/'config/experiment.json')
t['status']='AUTHORIZED_LOWER_ROW_MINUS1_OUTER2_SLIT_DEPTH62_ROI_Z50'
roi=t['ROI'];roi['center_mm']=[0.,50.];roi['center_xyz_mm']=[0.,0.,50.]
roi['height_reference'].update(absolute_center_z_mm=50.,distance_mm=50.)
for j in (0,1,4,5):
 assert t['geometry_mm']['inner_centers_xz_mm'][j][1]==5.5
 t['geometry_mm']['inner_centers_xz_mm'][j][1]=4.5
t['lower_row_change']=dict(parent_indices_0based=[0,1,4,5],translation_z_mm=-1.,old_center_z_mm=5.5,new_center_z_mm=4.5,
 physical_prisms=20,all_depth_segments=True,other_centers_unchanged=True,
 guaranteed_yoke_gap_all_angles_mm=4.5-2.5*2**.5,reason='Red marks in user attached center section; leave >=0.5mm even at worst square rotation')
t['outer_angle_reduction']=dict(variables=['front_back_shared','center'],physical_layer_to_variable=[27,28,27],left_right_mirror=True)
oldx=spec['initial_x_rad'];assert oldx[27]==oldx[28]==oldx[29]
spec.update(ROI_center_z_mm=50.,initial_J=None,initial_mean_mT=None,resume_from_best=False,
 objective_weight_pending_initial_evaluation=True,initial_field_reused_without_resolve=False,
 initial_x_rad=oldx[:29],angle_bounds_rad=spec['angle_bounds_rad'][:29],
 source_initial_file='source/initial_depth60_z36_validated.json',
 changed_physics=['Lower only inner parents0,1,4,5 by1mm','ROI center z50mm','Outer front/back shared angle:29 variables'])
write(R/'config/geometry_template.json',t);write(R/'config/experiment.json',spec)
shutil.copy2(S/'source/initial_depth60_z36_validated.json',R/'source/initial_depth60_z36_validated.json')
mapping=read(S/'validation/initial_mapping.json');mapping.update(initial_angles_rad=oldx[:29],original_30_angles_rad=oldx,
 reduction_full30_to_reduced29=list(range(29))+[27],previous_slit_trial12_not_used=True,previous_z32_trial30_not_used=True,ROI_center_xyz_mm=[0,0,50])
write(R/'validation/initial_mapping.json',mapping)
sc=read(S/'validation/segmented_configuration.json');sc.update(reduced_variables=29,outer_variables=2,physical_outer_magnets=6,lower_row_change=t['lower_row_change'])
write(R/'validation/segmented_configuration.json',sc)
shutil.copy2(S/'code/design3d.py',R/'code/design3d_full30.py')
shutil.copy2(D/'design3d_reduced.py',R/'code/design3d.py')
p=R/'code/gpu_search.py';v=p.read_text();v=v.replace("'roi_objective.py','design3d.py'","'roi_objective.py','design3d.py','design3d_full30.py'");p.write_text(v)
scripts=['run_study.py','validate_gradient.py','validate_geometry.py','audit_final_geometry.py','verify_contact_faces.py','finalize.py',
 'render_geometry.py','render_slit_detail.py','export_surface.py','report_run.py','complete_local.py','check_job_completion.py','runtime_status.py',
 'status_local.py','seal_best_after_failure.py','diagnose_saved_matrix.py','localize_failed_matrix.py','run_pipeline.py','render_final_detail.py']
for n in scripts:
 v=(SD/n).read_text(encoding='utf8').replace(OLD,NEW).replace('outer3_slit_depth62_z32_design',D.name)
 for a,b in [('ROI at z=32','ROI at z=50'),('ROI z32','ROI z50'),('ROI z32','ROI z50'),('[0,0,32]','[0,0,50]'),('maxz<30.5','maxz<48.5'),('np.array([.032])','np.array([.050])'),('size=30','size=29'),('np.zeros(30)','np.zeros(29)'),('np.eye(30)','np.eye(29)'),('variables=30','variables=29'),('segmented30','segmented29')]:v=v.replace(a,b)
 if n=='validate_geometry.py':v=v.replace('for j in (27,28,29):','for j in (0,3,27,28):')
 if n=='validate_gradient.py':
  v=v.replace('for j in (6,28):','for j in (0,27,28):').replace('directions=[mixed]','directions=[np.eye(29)[27],np.eye(29)[28],mixed]')
  v=v.replace("scope='ROI moved to z32: one deterministic mixed all30 Taylor direction with two independent perturbation fields; state/volume observation, two residual derivatives and GPU/CPU tangent actions checked. Unchanged geometry derivatives already passed three independent outer-angle Taylor directions at z36.'", "scope='Lowered row and ROI z50;29 variables; independent outer shared-end,central,and mixed Taylor directions; three residual derivatives; original precision preserved.'")
 if n=='run_study.py':v=v.replace("assert row['nonlinear_residual']<1e-12 and row['mean_mT']>=28.","assert row['nonlinear_residual']<1e-12\n    row['initial_mean_feasible']=row['mean_mT']>=28.")
 ast.parse(v);(D/n).write_text(v,encoding='utf8')
prior=read(S/'validation/yoke_connection_audit.json')
write(R/'validation/reused_geometry_cases.json',dict(passed=prior['passed'],source_run=OLD,source_sha256=sha(S/'validation/yoke_connection_audit.json'),
 cases=[q for q in prior['cases'] if q['case']!='final'],scope='Yoke/outer CAD unchanged; original checks are evidence for yoke only; new inner locations checked separately.'))
scope=read(S/'validation/slit_scope.json');scope.update(previous_run=OLD,ROI_only_change=False,ROI_new_z_mm=50,lower_row_change=t['lower_row_change'],outer_variables=2)
write(R/'validation/slit_scope.json',scope)
refs={p.relative_to(P).as_posix():sha(p) for root in (S/'code',S/'config',S/'output',SD) for p in root.rglob('*') if p.is_file()}
write(R/'validation/previous_designs_before.json',refs)
write(R/'validation/code_manifest.json',{p.relative_to(R).as_posix():sha(p) for p in (R/'code').iterdir() if p.is_file()})
write(R/'task_timing.json',dict(task_started_utc='2026-11-02T02:18:00+00:00',preparation_finished_utc=utc(),preparation_script_s=time.perf_counter()-start,stages=[],scope='Includes image retrieval,configuration,verification; Windows monotonic stage walls.'))
print(json.dumps(dict(prepared=NEW,initial_variables=29,lowered_parent_indices=[0,1,4,5],ROI_center=[0,0,50])))
