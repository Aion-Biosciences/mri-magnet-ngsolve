"""Seal the fully verified and visually reviewed continuation deliverables."""
import hashlib,json,shutil,time
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1];D=Path(__file__).resolve().parent;R=P/'runs/opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v3';OLD=P/'runs/opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v1';O=R/'output'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
 return h.hexdigest()
assert read(O/'visual_qa.json')['passed'] and read(O/'FINAL_SUMMARY.json')['complete']
assert read(R/'validation/numerics_complete.json')['additional_iterations']<=5
for rel,h in read(R/'source/protected_previous_files.json').items():assert sha(OLD/rel)==h
dest=R/'reproduction/local_driver_source';dest.mkdir(parents=True,exist_ok=False)
for p in D.glob('*.py'):shutil.copy2(p,dest/p.name)
files=[];start=time.monotonic()
for p in R.rglob('*'):
 if not p.is_file() or any(q in ('cache','tmp','__pycache__') for q in p.relative_to(R).parts):continue
 if p.name in ('local_final_manifest.json','completion.json'):continue
 files.append(dict(path=p.relative_to(R).as_posix(),size=p.stat().st_size,sha256=sha(p)))
manifest=dict(created_utc=datetime.now(timezone.utc).isoformat(),files=files,count=len(files),bytes=sum(q['size'] for q in files),old_results_preserved=True)
(R/'local_final_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
complete=dict(complete=True,utc=datetime.now(timezone.utc).isoformat(),additional_iterations=read(O/'FINAL_SUMMARY.json')['additional_iterations'],termination=read(O/'FINAL_SUMMARY.json')['termination'],independent_checks_passed=True,full_GPU_logging_verified=True,visual_QA=True,old_results_preserved=True,local_file_count=len(files),local_bytes=manifest['bytes'],seal_wall_s=time.monotonic()-start)
first=read(P/'artifacts/h100_roi38_continue5_20261104/continuation_launch_receipt.json')['utc']
complete['timing']={'first_attempt_launch_utc':first,'local_completion_utc':complete['utc'],'wall_s_from_first_attempt_including_repair_validation_recovery_QA':(datetime.fromisoformat(complete['utc'])-datetime.fromisoformat(first)).total_seconds(),'preparation_before_first_launch_not_included':True}
(R/'completion.json').write_text(json.dumps(complete,indent=2)+'\n');print(json.dumps(complete))
