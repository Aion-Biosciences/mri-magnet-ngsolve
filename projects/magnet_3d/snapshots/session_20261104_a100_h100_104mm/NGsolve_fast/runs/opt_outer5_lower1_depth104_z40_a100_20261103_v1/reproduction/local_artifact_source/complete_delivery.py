"""Seal locally QA-reviewed artifacts, retaining the failed optimization status."""
import hashlib,json,shutil
from pathlib import Path
from datetime import datetime,timezone
from pypdf import PdfReader
P=Path(__file__).resolve().parents[1];D=Path(__file__).resolve().parent
R=P/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v1';O=R/'output'
A=P/'artifacts/axis_depth104_z40_a100_20261103_v1';M=P/'artifacts/lambda104_readonly_20261103'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
now=datetime.now(timezone.utc);assert read(R/'independent_checks/results.json')['accepted']
assert read(R/'validation/final_slit_geometry.json')['passed']
assert read(R/'validation/a100_all_execution_metadata.json')['passed']
status=json.loads((M/'final_readonly_status.log').read_text().splitlines()[0])
assert not status['active_run_processes'] and not status['active_lock_present']
assert status['recovery']['status']=='completed'
write(R/'validation/final_remote_readonly_status.json',status)
pdf=O/'pdf/magnet_optimization_depth104_ROI40_A100_report.pdf'
pages=PdfReader(pdf).pages;assert len(pages)==11
assert all(len(p.extract_text())>80 and '\ufffd' not in p.extract_text() for p in pages)
rendered=sorted((O/'pdf/qa_render_2').glob('page-*.png'));assert len(rendered)==11
figs=[O/x for x in ('geometry_3d.png','yoke_connection_detail.png','lower_row_detail.png','global_field_streamlines_v2.png','field_sections.png','residual_sections.png','iteration_timing.png','optimization_progress.png')]+[A/'center_axis_field_gradient.png']
assert all(p.is_file() for p in figs)
qa=dict(reviewed_utc=now.isoformat(),PDF_pages=11,render_dpi=100,all_pages_visually_reviewed=True,
 checked=['Japanese glyphs, text overlap and clipping','100 magnets / 104 mm dimensions','equal-scale actual geometry, slit air and 3 mm bottom','ROI z40 and all plot units','p4/p5 axis comparison and near-field caveat','guard stop versus provisional candidate','actual worker counts versus callback iterations'],
 corrections=['3D title spacing','global-field stale 100 mm / 92 magnets annotation corrected to 104 mm / 100 magnets','performance plot now uses actual completed workers; legacy gradient_count is an internal request/cache count'],
 numerical_results_modified=False,
 page_images=[dict(path=p.relative_to(P).as_posix(),sha256=sha(p)) for p in rendered],
 figures=[dict(path=p.relative_to(P).as_posix(),sha256=sha(p)) for p in figs],pdf_sha256=sha(pdf))
write(R/'validation/artifact_QA.json',qa)
origin=read(R/'retrieval_manifest.json');changes=[];verified=0
for row in origin['files']:
 p=P/row['path'];assert p.exists(),row['path']
 if sha(p)!=row['sha256']:changes.append(row['path'])
 else:verified+=1
allowed={str((O/f).relative_to(P).as_posix()) for f in ('geometry_3d.png','geometry_3d_metadata.json')}
assert set(changes)<=allowed,changes
write(R/'validation/retrieved_source_integrity.json',dict(verified_files=verified,postprocessing_only_changes=changes,numerical_inputs_and_results_unchanged=True,bundle_sha256=read(M/'completed_results_v1.json')['sha256']))
clock=read(O/'timing_summary.json');stamp=now.isoformat()
clock.update(as_of_utc=stamp,finished_utc=stamp,wall_s_from_verified_login=(now-datetime.fromisoformat(clock['started_utc'])).total_seconds(),final_QA_complete=True)
clock['local_artifact_stages']=[json.loads(x) for x in (O/'local_artifact_timing.jsonl').read_text().splitlines()]
clock['included_scope']+=' Includes local figure revisions, saved-sample redraw, safe-restart source assessment and final PDF QA.'
clock['timing_scope_note']='The PDF records the earlier reporting snapshot; this JSON records final QA completion. Untimed local review intervals are included in total wall time, not assigned fabricated per-stage CPU durations.'
write(O/'timing_summary.json',clock)
summary=read(O/'FINAL_SUMMARY.json');summary.update(complete=True,artifact_QA_pending=False,artifact_QA=qa,elapsed_time_summary=clock,safe_restart_assessment=read(R/'validation/safe_restart_assessment.json'),final_remote_status=status,optimization_converged=False,provisional_design=True)
write(O/'FINAL_SUMMARY.json',summary)
backup=R/'reproduction/end_to_end_before_validation.json'
assert not backup.exists();shutil.copyfile(R/'end_to_end.json',backup)
end=read(R/'end_to_end.json');end.update(complete=True,completion_meaning='Provisional result independently validated, local deliverables QA complete; optimization did NOT converge.',independent_validation_pending=False,optimization_converged=False,artifact_QA_complete=True,finished_utc=stamp)
write(R/'end_to_end.json',end)
write(R/'validation/delivery_complete.json',dict(finished_utc=stamp,local_deliverables_complete=True,optimization_converged=False,provisional=True,root_cause_resolved=False,safe_restart_performed=False,remote_jobs_finished=True,instance_stopped=False,git_operations=False,Space_upload=False,PDF_pages=11,PDF_bytes=pdf.stat().st_size,PDF_sha256=sha(pdf),total_wall_s=clock['wall_s_from_verified_login']))
# Preserve exact remotely executed drivers separately from the final local presentation source.
dest=R/'reproduction/local_artifact_source';dest.mkdir(exist_ok=False)
for p in D.glob('*.py'):shutil.copyfile(p,dest/p.name)
extra=[pdf,*figs,O/'metrics.csv',O/'angles.csv',O/'FINAL_SUMMARY.json',O/'timing_summary.json',R/'validation/artifact_QA.json',R/'validation/safe_restart_assessment.json',A/'center_axis_field_gradient.csv',A/'stationary_candidates.csv',A/'method_and_source.json',A/'README_ja.md']
write(O/'delivery_manifest.json',dict(created_utc=stamp,files=[dict(path=p.relative_to(P).as_posix(),bytes=p.stat().st_size,sha256=sha(p)) for p in extra]))
print(json.dumps(dict(complete=True,optimization_converged=False,PDF_pages=11,total_wall_s=clock['wall_s_from_verified_login'],pdf_bytes=pdf.stat().st_size,verified_original_files=verified,changed_only_presentation=changes)))
