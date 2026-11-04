"""Seal artifacts only after explicit visual review and final process check."""
import hashlib,json,shutil
from pathlib import Path
from datetime import datetime,timezone
from pypdf import PdfReader
P=Path(__file__).resolve().parents[1];D=Path(__file__).resolve().parent;R=P/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v2';O=R/'output';A=P/'artifacts/axis_depth104_z40_a100_20261103_v2';M=P/'artifacts/lambda104_readonly_20261103'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
 return h.hexdigest()
for name in ('recovery_integrity','final_slit_geometry','a100_all_execution_metadata','exact_CUDA_local_trace','recovery_cold','recovery_sensitivity'):
 assert read(R/'validation'/f'{name}.json')['passed'],name
assert read(R/'independent_checks/results.json')['accepted']
status=json.loads((M/'recovery_final_readonly_status.log').read_text().splitlines()[0]);assert not status['active'];assert status['validation/recovery_numerics_complete.json']['complete']
write(R/'validation/final_remote_readonly_status.json',status)
qa=read(R/'validation/visual_review.json');assert qa['all_pages_visually_reviewed'] and qa['figures_visually_reviewed']
pdf=O/'pdf/magnet_optimization_depth104_ROI40_A100_recovery_report.pdf';pages=PdfReader(pdf).pages
assert len(pages)==qa['PDF_pages'] and sha(pdf)==qa['pdf_sha256']
assert all(len(p.extract_text())>80 and '\ufffd' not in p.extract_text() for p in pages)
rendered=sorted((O/'pdf'/qa['render_folder']).glob('page-*.png'));assert len(rendered)==len(pages)
figs=[O/x for x in ('geometry_3d.png','yoke_connection_detail.png','lower_row_detail.png','global_field_streamlines_v2.png','field_sections.png','residual_sections.png','iteration_timing.png')]+[A/'center_axis_field_gradient.png']
assert all(p.is_file() for p in figs)
qa.update(page_images=[dict(path=p.relative_to(P).as_posix(),sha256=sha(p)) for p in rendered],figures=[dict(path=p.relative_to(P).as_posix(),sha256=sha(p)) for p in figs]);write(R/'validation/artifact_QA.json',qa)
origin=read(R/'retrieval_manifest.json');changed=[];verified=0
for row in origin['files']:
 p=P/row['path'];assert p.exists()
 if sha(p)!=row['sha256']:changed.append(row['path'])
 else:verified+=1
allowed={str((A/n).relative_to(P).as_posix()) for n in ('center_axis_field_gradient.png','method_and_source.json','README_ja.md','deliverable_manifest.json','make_deliverables.py')}
assert set(changed)<=allowed,changed
write(R/'validation/retrieved_source_integrity.json',dict(verified_files=verified,presentation_only_changes=changed,numerical_inputs_results_unchanged=True,bundle_sha256=read(M/'completed_results_v2.json')['sha256']))
now=datetime.now(timezone.utc);start=datetime.fromisoformat('2026-11-03T05:09:58.594413+00:00');login=datetime.fromisoformat(read(M/'connection_result.json')['utc']);stages=read(R/'recovery_timing.json')
clock=dict(finished_utc=now.isoformat(),recovery_started_utc=start.isoformat(),recovery_elapsed_wall_s=(now-start).total_seconds(),verified_login_utc=login.isoformat(),overall_elapsed_wall_s_from_login=(now-login).total_seconds(),prior_optimizer_wall_s=2839.379794,restart_optimizer_wall_s=next(v['wall_s'] for v in stages if v['stage']=='optimize'),recovery_stages=stages,local_artifact_stages=[json.loads(s) for s in (O/'local_artifact_timing.jsonl').read_text().splitlines()],performance=read(O/'performance_summary.json'),scope='UTC elapsed totals include setup, diagnosis, rebuild, failed preparatory attempts, validation, optimization, monitoring waits, retrieval, local plotting and PDF QA. Prior optimization is separately measured. Earlier proposal geometry and approval before first verified SSH login are excluded. These elapsed times are not CPU/GPU kernel times.',unassigned_intervals='Review/monitoring/transfer gaps are included in overall elapsed time without fabricated per-stage durations.')
write(O/'timing_summary.json',clock)
summary=read(O/'FINAL_SUMMARY.json');summary.update(complete=True,artifact_QA_pending=False,artifact_QA=qa,timing_summary=clock,integrity=read(R/'validation/recovery_integrity.json'),final_remote_status=status,optimization_converged=False,provisional_design=True,minimum_gap_margin_mm=summary['geometry']['minimum_all_noncontact_gap_mm']-.5)
write(O/'FINAL_SUMMARY.json',summary)
done=dict(finished_utc=now.isoformat(),complete=True,completion_meaning='30-major-iteration candidate independently validated; artifacts retrieved and visually reviewed. Iteration limit is not optimality convergence.',optimization_converged=False,provisional_design=True,root_cause_fixed_for_tested_failed_mesh=True,all_historical_guard_causes_certified=False,remote_jobs_finished=True,instance_stopped=False,git_operations=False,Space_upload=False,PDF_pages=len(pages),PDF_bytes=pdf.stat().st_size,PDF_sha256=sha(pdf),recovery_elapsed_wall_s=clock['recovery_elapsed_wall_s'],overall_elapsed_wall_s_from_login=clock['overall_elapsed_wall_s_from_login'])
write(R/'completion.json',done)
dest=R/'reproduction/local_artifact_source';dest.mkdir(exist_ok=False)
for p in list(D.glob('*.py'))+list(D.glob('*.md')):shutil.copyfile(p,dest/p.name)
extra=[pdf,*figs,O/'metrics.csv',O/'angles.csv',O/'original_restart_final_comparison.csv',O/'FINAL_SUMMARY.json',O/'timing_summary.json',R/'validation/artifact_QA.json',R/'validation/recovery_integrity.json',R/'completion.json',A/'center_axis_field_gradient.csv',A/'stationary_candidates.csv',A/'method_and_source.json']
write(O/'delivery_manifest.json',dict(created_utc=now.isoformat(),files=[dict(path=p.relative_to(P).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in extra]))
print(json.dumps(done))
