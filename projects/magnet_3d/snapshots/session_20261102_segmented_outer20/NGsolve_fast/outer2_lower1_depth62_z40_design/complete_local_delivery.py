"""Finalize completed local science, separately recording an unexecuted denied save."""
import json,hashlib
from datetime import datetime,timezone
from pathlib import Path
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer2_lower1_depth62_z40_20261102_v1';A=P/'artifacts/axis_z40_20261102_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,v:p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
now=datetime.now(timezone.utc);s=read(R/'output/FINAL_SUMMARY.json');clock=read(R/'task_timing.json')
assert s['complete'] and s['independent_checks']['accepted'] and read(R/'validation/visual_QA.json')['passed']
assert read(R/'validation/job_completion.json')['all_execution_jobs_finished']
folder=R/'tmp/library_transfer_current'
assert not (folder/'upload_result.txt').exists() and not (folder/'upload_stderr.txt').exists()
request=read(folder/'upload_request.json')
blocked=dict(action='Save the ordered report PDF and center-axis PNG batch to the user Library/Space using the current official prepared helper',
 targets=[q['local_path'] for q in request['uploads']],destination='Current user private Library/Space',
 status='denied_before_execution',saved_file_count=0,library_file_ids=[],process_started=False,outcome_uncertain=False,
 reason='Automatic approval review: trusted user request authorizes creating report and graph but does not explicitly authorize both sensitive artifacts being saved to external Library/Space.',
 required_next_action='Obtain explicit user approval for these two files and the current-user Space destination; retry the same unexecuted operation once only with new relevant approval evidence.',
 no_bypass_or_retry=True)
write(R/'validation/Library_save_blocker.json',blocked)
end=dict(local_work_complete=True,numerical_candidate_independently_validated=True,optimization_converged=False,
 optimization_ended_with_error=True,termination=s['termination'],all_numerical_jobs_finished=True,
 artifacts_visual_QA_passed=True,requested_Library_save_complete=False,Library_save=blocked,
 task_started_utc=clock['task_started_utc'],local_delivery_closed_utc=now.isoformat(),
 total_elapsed_including_preparation_numerics_QA_and_denied_save_s=(now-datetime.fromisoformat(clock['task_started_utc'])).total_seconds(),
 timing_scope='From first unique-run preparation; earlier instruction-reading time not included. Includes completed stages, pauses/monitoring/QA and failed approval attempt. No optimization restart. Exact numerical-stage wall times in task_timing.json.',
 optimization_wall_s=sum(q['wall_s'] for q in clock['stages'] if q['stage']=='optimize'),
 independent_checks_and_field_plots_s=sum(q['wall_s'] for q in clock['stages'] if q['stage']=='independent_and_field_plots'),
 output_report=request['uploads'][0]['local_path'],output_graph=request['uploads'][1]['local_path'])
write(R/'output/delivery_completion.json',end);write(R/'end_to_end.json',end)
write(R/'condition_stage.json',dict(stage='local_complete_Library_save_denied',utc=now.isoformat(),local_complete=True,upload_complete=False,no_numerical_jobs_running=True))
files=sorted([*Path(__file__).parent.glob('*.py'),*A.glob('*.py'),*A.glob('*.csv'),*A.glob('*.json'),*A.glob('*.png'),*R.joinpath('output').glob('*.json'),*R.joinpath('output').glob('*.csv'),*R.joinpath('output').glob('*.png'),*R.joinpath('output/pdf').glob('*.pdf')])
manifest=[dict(path=str(p.relative_to(P)),bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in files]
write(R/'output/local_delivery_manifest.json',dict(created_utc=now.isoformat(),items=manifest,source_state_manifests='validation/code_manifest.json,final_audit.json;axis/method_and_source.json contains saved-field hashes'))
brief=dict(started_utc=clock['task_started_utc'],finished_utc=now.isoformat(),total_wall_s=end['total_elapsed_including_preparation_numerics_QA_and_denied_save_s'],optimization_wall_s=end['optimization_wall_s'],independent_checks_s=end['independent_checks_and_field_plots_s'],iterations=s['iterations'],selected=Path(read(R/'results/selected_candidate.json')['source_folder']).name,
 initial={k:s['initial'][k] for k in ['mean_mT','total_RMS_ppm','residual_RMS_ppm','gradient_norm_T_m','J']},final={k:s['final_p4'][k] for k in ['mean_mT','total_RMS_ppm','residual_RMS_ppm','gradient_norm_T_m','J','minimum_gap_mm']},improvements=s['improvement_percent'],diagnostics=s['diagnostics'],independent=s['independent_checks']['discretization_comparisons'],upload_saved=0,upload_status='denied_before_execution')
write(R/'output/final_brief.json',brief);print(json.dumps(brief))
