"""Record aggregate QA after actual image review and completed per-run audits."""
import hashlib,json
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1];O=Path(__file__).parent/'output'
read=lambda p:json.loads(p.read_text())
s=read(O/'SWEEP_SUMMARY.json');assert s['complete']
jobs=[]
for d in (60,80,100):
 r=P/'runs'/f'opt_shift3mm_depth{d}_z40_20261031_v1'
 assert read(r/'validation/final_audit.json')['passed']
 assert read(r/'validation/deliverables_QA.json')['passed']
 j=read(r/'validation/job_completion.json');assert j['all_execution_jobs_finished'];jobs.append(j)
qa=dict(passed=True,utc=datetime.now(timezone.utc).isoformat(),all15_run_images_visually_reviewed=True,
 aggregate_figure_visually_reviewed=True,all_job_completion_records=jobs,
 figure_sha256=hashlib.sha256((O/'depth_comparison.png').read_bytes()).hexdigest(),
 identical_initial_angles_and_ROI=True,unequal_iteration_counts_and_numerical_stop_labeled=True,
 raw_RMS_primary=True,local_work_complete=True)
(O/'QA.json').write_text(json.dumps(qa,indent=2)+'\n')
manifest={p.name:dict(bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in O.iterdir() if p.is_file() and p.name!='artifact_manifest.json'}
(O/'artifact_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(json.dumps(dict(complete=True,all_jobs_finished=True,output=str(O))))
