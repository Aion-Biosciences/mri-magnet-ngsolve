import json,hashlib,zipfile,datetime,os
from pathlib import Path
import psutil
R=Path(__file__).resolve().parent
def load(p):return json.loads(p.read_text(encoding='utf8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
live=[]
for p in psutil.process_iter(['pid','name','cmdline']):
 try:
  cmd=' '.join(p.info['cmdline'] or [])
  if p.pid!=os.getpid() and 'python' in (p.info['name'] or '').lower() and R.name in cmd and any(x in cmd for x in ['runner.py','phase_driver.py','monitor.py','run_with_progress.py']):live.append(dict(pid=p.pid,command=cmd))
 except psutil.Error:pass
assert not live,live
paths=[R/'logs/optimize_base_job.json']+[R/'validation'/x/'logs'/('validate_'+x+'_job.json') for x in ['base','refined','expanded']]
if (R/'logs/restore_base_job.json').exists():paths.append(R/'logs/restore_base_job.json')
jobs=[load(p) for p in paths];assert all(j['status']=='completed' and j['exit_code']==0 for j in jobs)
src=load(R/'reference/source_hashes.json');assert all(sha(Path(x['path']))==x['sha256'] for x in src)
manifest=load(R/'delivery/bundle_manifest.json');archive=R/'delivery/main20x20_inner18_vgap1p6_ROIz40_mean60_repro.zip'
with zipfile.ZipFile(archive) as z:
 assert z.testzip() is None
 assert all(hashlib.sha256(z.read(x['path'])).hexdigest()==x['sha256'] and sha(R/x['path'])==x['sha256'] for x in manifest)
saved=[]
for tag in ['png','zip']:
 d=load(R/'transfer_helpers'/f'{tag}_create_receipt.json');assert d['status']=='succeeded';saved.append(dict(library_file_id=d['library_file_id'],file_name=d['file_name'],bytes=d['file_size_bytes'],local_path=str(R/'delivery'/d['file_name'])))
heavy=load(R/'delivery/heavy_local_files.json');assert all(sha(Path(x['absolute_local_path']))==x['sha256'] for x in heavy)
s=load(R/'delivery/summary.json');o=dict(completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),live_case_jobs=[],job_results=jobs,source_files_unchanged=len(src),bundle_manifest_files=len(manifest),bundle_bytes=archive.stat().st_size,bundle_sha256=sha(archive),heavy_files=len(heavy),heavy_bytes=sum(x['size_bytes'] for x in heavy),heavy_hashes_verified=True,library=saved,blocking_issues=[],EC2_operations=False,Git_operations=False,new_3D_analysis=False,initialization='Exact adopted ROI40 mean60mT parameters; middle row down1mm/top row down2mm; cold field on new geometry mesh',mean_floor_T=.06,all_mean_constraints_passed=s['all_mean_constraints_passed'],min_validated_mean_T=s['min_validated_mean_T'],strict_KKT_passed=s['strict_solver_success'],practical_termination=s['practical_termination'],local_library_metadata='Library create succeeded; Windows os.setxattr unsupported, identities preserved in JSON receipts, no reupload')
(R/'delivery/completion.json').write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(o))
