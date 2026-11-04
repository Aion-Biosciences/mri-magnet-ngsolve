"""Seal verified local outputs and provenance after visual QA; no solver or upload."""
import hashlib,json,sys,math
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1];N='opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v1';R=P/'runs'/N;O=R/'output';A=P/'artifacts/lambda104_z38_xy15_h100_20261104';AX=P/'artifacts/axis_depth104_z38_xy15_h100_20261104_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
 return h.hexdigest()
assert read(A/'retrieval_receipt.json')['verified'] and read(R/'independent_checks/results.json')['accepted']
for f in ['final_slit_geometry.json','gpu_all_execution_metadata.json','gpu_preflight.json','initial_gradient_validation.json']:
 assert read(R/'validation'/f)['passed'],f
assert read(O/'visual_qa.json')['passed']
assert read(A/'final_job_state.json')['task_jobs_finished']
prep=read(R/'source/preparation_manifest.json');old=P/'runs'/prep['source_run']
for rel,expected in prep['protected_source_hashes'].items():assert sha(old/rel)==expected,rel
result=read(R/'results/optimization_result.json');checks=read(R/'independent_checks/results.json');perf=read(O/'performance_summary.json');timing=read(O/'timing_summary.json')
guard=read(R/'validation/numerical_guard_audit.json');final=checks['checks']['cold'];initial=read(R/'baseline/fit_result.json')
events=[json.loads(s) for s in (R/'progress.jsonl').read_text().splitlines() if s.strip()]
major=max([q['iteration'] for q in events if q.get('stage') in ['optimizer_iteration','rejected_infeasible_geometry_iterate']],default=0)
term=dict(result['termination']);diagnostics=[]
for p in sorted((R/'evaluations').glob('*/results/field/failure.json')):
 q=read(p);diagnostics.append(dict(path=p.relative_to(R).as_posix(),error=q.get('error'),failed_candidate_adopted=False))
now=datetime.now(timezone.utc);timing['complete_utc']=now.isoformat();timing['overall_wall_s_from_login']=(now-datetime.fromisoformat(timing['verified_login_utc'])).total_seconds()
artifact_stages=[json.loads(s) for s in (O/'local_artifact_timing.jsonl').read_text().splitlines() if s.strip()]
timing['stages']=[q for q in timing['stages'] if not q['stage'].startswith('local_')]+[dict(q,stage='local_'+q['stage']) for q in artifact_stages]
(O/'timing_summary.json').write_text(json.dumps(timing,indent=2)+'\n')
pdf=O/'pdf/H100_ROI38_magnet_optimization_report.pdf';assert pdf.is_file()
summary=dict(complete=True,utc=now.isoformat(),run=N,initial=initial,final_independent_cold=final,selected_candidate=Path(result['selected']['source_folder']).name,termination=term,major_iterations=major,raw_optimizer_iterations=result['iterations'],strict_KKT_certified=False,independent_checks=checks['discretization_comparisons'],GPU_execution=read(R/'validation/gpu_all_execution_metadata.json'),symmetry_guard=guard,field_failures=diagnostics,performance=perf,timing=timing,ROI_full_dimensions_xyz_mm=[15,15,3],ROI_center_xyz_mm=[0,0,38],initial_source='ROI36 phase2 verified candidate106; not optimizer-converged',source_run_unchanged=True,task_jobs_finished=True,instance_lifecycle_changed=False,report_pdf=str(pdf),report_sha256=sha(pdf),retrieval_receipt=read(A/'retrieval_receipt.json'),manufacturability_certified=False,Git_push=False,Space_upload=False)
geometry=read(R/'validation/final_slit_geometry.json');spec=read(R/'config/experiment.json')
summary['constraint_margins']=dict(mean_mT=final['mean_mT']-spec['mean_floor_T']*1000,noncontact_gap_mm=final['minimum_gap_mm']-.5,yoke_remaining_thickness_mm=geometry['minimum_remaining_thickness_mm']-3.,minimum_angle_bound_margin_deg=math.degrees(min(min(x-lo,hi-x) for x,(lo,hi) in zip(final['angles_rad'],spec['angle_bounds_rad']))),gradient_1T_per_m_is_soft_only=True)
(O/'FINAL_SUMMARY.json').write_text(json.dumps(summary,indent=2)+'\n')
manifest=[]
for root in [R,P/'outer5_lower1_depth104_z38_xy15_h100_design',AX]:
 for p in sorted(root.rglob('*')):
  if not p.is_file() or any(v in p.relative_to(root).parts for v in ['cache','tmp','__pycache__']):continue
  if p.name in ['completion.json','local_final_manifest.json']:continue
  manifest.append(dict(path=p.relative_to(P).as_posix(),bytes=p.stat().st_size,sha256=sha(p)))
(O/'local_final_manifest.json').write_text(json.dumps(dict(files=manifest,count=len(manifest),bytes=sum(q['bytes'] for q in manifest)),indent=2)+'\n')
(R/'completion.json').write_text(json.dumps(dict(complete=True,utc=now.isoformat(),verified_local_results=True,visual_QA=True,source_protected=True,independent_checks_accepted=True,optimization_converged=term['optimizer_success'],major_iterations=major,local_file_count=len(manifest),local_bytes=sum(q['bytes'] for q in manifest)),indent=2)+'\n')
print(json.dumps(dict(complete=True,run=N,major_iterations=major,termination=term,final={k:final[k] for k in ['J','mean_mT','total_RMS_ppm','residual_RMS_ppm','gradient_norm_T_m']},pdf=str(pdf),local_files=len(manifest),local_bytes=sum(q['bytes'] for q in manifest))))
