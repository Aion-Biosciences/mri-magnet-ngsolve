"""Prepare the newly authorized fixed geometry only after the prior report is complete."""
from pathlib import Path
import json,hashlib,shutil,datetime,ast
B=Path(__file__).resolve().parent
S=B/'A60_four_inner3_outward2_ROI10x2_strength300_opt50_20261021'
R=B/'A60_four_inner3_outer2_inner_original_ROI10x2_strength300_opt30_20261021'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert not R.exists(),'Inspect existing run before restarting'
assert read(S/'results/artifact_review.json')['visual_inspection_passed']
assert read(S/'delivery_integrity.json')['CRC_passed']
manifest=read(S/'checksums_manifest.json')
for n,q in manifest.items():assert sha(S/n)==q['sha256'],n
for n in ['code','config','control','reference','results/base_mesh','logs','checkpoints','figures']:(R/n).mkdir(parents=True,exist_ok=False)
def save(n,q):(R/n).write_text(json.dumps(q,indent=2,ensure_ascii=False),encoding='utf-8')
cold=read(S/'results/cold_verification.json')['cold'];case=read(S/'config/case.json')
case['status']='outer_pair_outward2_inner_pair_original_ROI10_fixed_stage1_max30'
case['geometry_mm']['inner_centers_x_mm']=[-49/3,-43/6,43/6,49/3]
case['geometry_mm']['position_update']='Keep outer pair x=+-49/3 mm; return only inner pair to x=+-43/6 mm. Fixed positions.'
case['angles'].update(initial_deg_left_to_right=cold['theta_deg'],magnetization_angles_deg_initial=cold['theta_deg'])
case['strengths']['inner_initial']=cold['strengths'];save('config/case.json',case)
opt=read(S/'config/optimization.json')
opt.update(previous_run=str(S),source_run=str(R),mesh_file=str(R/'results/base_mesh/mesh.vol'),
 initial_solution=str(R/'results/zero_seed.sol'),initial_parameters=cold['parameters'],max_iterations=30,
 previous_completed_iterations=0,previous_other_geometry_iterations=49,same_ROI_total_iteration_cap=30,
 created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),ROI_changed=False,geometry_changed=True,
 same_objective_continuation=False,optimizer_state_restored=False,optimizer_memory_reset=True,
 optimizer_restart_reason='Changed fixed inner-pair positions; new mesh and caches; no inherited optimizer memory.',
 initial_state='Prior saved best magnetization and strength; cold solve on the new geometry.',
 objective_reference_J=None,objective_reference_ROI=str(R/'results/initial_ROI.npz'))
save('config/optimization.json',opt)
keep=['case_spec.py','solve_initial.py','engine8.py','run8.py','initialize_geometry.py','validate_new_geometry.py',
 'validate_final8.py','steel_diagnostics.py','material_law.py','objective.py','stable_objective.py','native_backend.py',
 'roi_evaluation.py','live_csv.py','make_figures8.py','plot_Bnorm_ROI10.py','review_artifacts.py',
 'write_report8.py','finalize_artifacts.py','package_results.py']
for n in keep:shutil.copyfile(S/'code'/n,R/'code'/n)
for a,b in [('results/cold_verification.json','reference/previous_cold_verification.json'),
 ('results/summary.json','reference/previous_summary.json'),('results/optimizer_result.json','reference/previous_optimizer_result.json'),
 ('results/gradient_validation.json','reference/previous_gradient_validation.json'),
 ('reference/prior_full_gradient_validation.json','reference/prior_full_gradient_validation.json'),
 ('results/source_tests.json','reference/prior_source_tests.json'),('results/ROI_definition_tests.json','reference/prior_ROI_definition_tests.json'),
 ('results/accuracy_validation.json','reference/previous_accuracy_validation.json'),
 ('reference/prior_software_versions.json','reference/prior_software_versions.json'),('config/case.json','reference/previous_case.json')]:shutil.copyfile(S/a,R/b)
save('reference/provenance.json',[dict(path=str(S/n),sha256=sha(S/n)) for n in
 ['checksums_manifest.json','config/case.json','config/optimization.json','results/base_mesh/mesh.vol','results/final_cold.sol',
 'results/cold_verification.json','results/gradient_validation.json']+['code/'+n for n in keep]])
def edit(n,pairs):
 p=R/'code'/n;s=p.read_text(encoding='utf-8')
 for a,b in pairs:
  assert a in s,(n,a);s=s.replace(a,b)
 ast.parse(s);p.write_text(s,encoding='utf-8')
edit('case_spec.py',[('[-49/3,-55/6,55/6,49/3]','[-49/3,-43/6,43/6,49/3]'),
 ('authorized fixed outward-2-mm placement','authorized outer-shifted and inner-original placement')])
edit('initialize_geometry.py',[
 ('for x in [-43/3,-43/6,43/6,43/3,0.]:','for x in [-55/6,55/6,0.]:'),
 ('old_centers_and_center_are_air=True','vacated_inner_centers_and_center_are_air=True,outer_pair_unchanged=True')])
edit('run8.py',[
 ('max 50 accepted iterations at the new fixed positions','max 30 accepted iterations at the new fixed positions'),
 ('assert PRIOR==0 and LIMIT==50','assert PRIOR==0 and LIMIT==30'),
 ('mesh_rebuild_required=True,mesh_rebuilt=True','mesh_rebuild_required=False,mesh_rebuilt=True,gradient_validation_pending=False')])
for n in ['make_figures8.py','plot_Bnorm_ROI10.py','review_artifacts.py','finalize_artifacts.py','package_results.py']:
 p=R/'code'/n;s=p.read_text(encoding='utf-8')
 s=s.replace('outward2','inner_return').replace('max 50','max 30').replace("/ 50",'/ 30').replace('<=50','<=30')
 s=s.replace('[-49/3,-55/6,55/6,49/3]','[-49/3,-43/6,43/6,49/3]')
 s=s.replace('Moved outward 2 mm: previous magnetization','Inner pair returned: previous magnetization')
 s=s.replace('Moved outward 2 mm: optimized magnetization; fixed bodies','Inner pair returned: optimized magnetization; fixed bodies')
 s=s.replace('Moved only: previous magnetization','Inner pair returned: previous magnetization')
 s=s.replace('Outward shift 2 mm','Outer pair shifted; inner pair returned')
 s=s.replace('Moved only, L960','Returned only, L960')
 ast.parse(s);p.write_text(s,encoding='utf-8')
save('results/status.json',dict(stage='new_geometry_preparation',optimizer_iteration=0,max_iterations=30,
 updated_utc=opt['created_utc'],theta_deg=cold['theta_deg'],strengths=cold['strengths'],
 previous_geometry_RMS_ppm=cold['RMS_ppm'],previous_geometry_mean_B_T=cold['mean_B_T'],
 new_centers_x_mm=case['geometry_mm']['inner_centers_x_mm'],positions_fixed=True,old_mesh_reused=False,old_point_cache_reused=False))
shutil.copyfile(__file__,R/'reference/prepare_inner_return.py')
print(json.dumps(dict(run=str(R),source_verified_files=len(manifest),centers_x_mm=case['geometry_mm']['inner_centers_x_mm'],
 initial_RMS_previous_geometry=cold['RMS_ppm'],max_iterations=30)))
