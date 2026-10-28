import json,hashlib,zipfile,datetime,os
from pathlib import Path
import psutil
R=Path(__file__).resolve().parent
def load(p):return json.loads(p.read_text(encoding='utf8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
live=[]
for p in psutil.process_iter(['pid','name','cmdline']):
 try:
  command=' '.join(p.info['cmdline'] or [])
  if p.pid!=os.getpid() and 'python' in (p.info['name'] or '').lower() and R.name in command and any(n in command for n in ['runner.py','guard.py']):live.append(dict(pid=p.pid,command=command))
 except psutil.Error:pass
assert not live,live
jobs=[load(R/'logs/optimize_base_job.json'),load(R/'logs/restore_base_job.json')]+[load(R/'validation'/x/'logs'/('validate_'+x+'_job.json')) for x in ['base','refined','expanded']]
assert all(j['status']=='completed' and j['exit_code']==0 for j in jobs)
source=load(R/'reference/source_hashes.json');assert all(sha(Path(x['path']))==x['sha256'] for x in source)
manifest=load(R/'delivery/bundle_manifest.json');archive=R/'delivery/main20x20_inner18_ROIz45_mean100_repro.zip'
with zipfile.ZipFile(archive) as z:
 assert z.testzip() is None
 assert all(hashlib.sha256(z.read(x['path'])).hexdigest()==x['sha256'] for x in manifest)
 assert all(sha(R/x['path'])==x['sha256'] for x in manifest)
saved=[]
for prefix in ['png','zip']:
 r=load(R/'transfer_helpers'/f'{prefix}_create_receipt.json');assert r['status']=='succeeded'
 saved.append(dict(library_file_id=r['library_file_id'],file_name=r['file_name'],bytes=r['file_size_bytes'],local_path=str(R/'delivery'/r['file_name'])))
heavy=load(R/'delivery/heavy_local_files.json');assert all(sha(Path(x['absolute_local_path']))==x['sha256'] for x in heavy)
out=dict(completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),status='COMPLETED_PRACTICAL_TERMINATION_AND_INDEPENDENT_VALIDATION',live_case_jobs=live,job_results=jobs,source_file_hashes_unchanged=len(source),bundle_manifest_files=len(manifest),bundle_bytes=archive.stat().st_size,bundle_sha256=sha(archive),heavy_files=len(heavy),heavy_bytes=sum(x['size_bytes'] for x in heavy),heavy_hashes_verified=True,library=saved,library_save_success=True,local_library_xattr_status='Unavailable on Windows os.setxattr; Library create succeeded and exact identity persisted in local JSON receipts, no reupload',EC2_operations=False,Git_operations=False,new_3D_analysis=False,blocking_issues=[],numerical_limitations=['Practical best-feasible stagnation termination; strict KKT not met','Fine and expanded cold solves accepted by documented roundoff-limited safeguard; strict2e-14 residual not met for those cases','Finite outer-boundary dependence0.0887mT; three measured variants meet100mT after documented angle-only correction','B-H table/extrapolation inherited; not manufacturing or physical material validation'])
(R/'delivery/completion.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(out,ensure_ascii=False))
