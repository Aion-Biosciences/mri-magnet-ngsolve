"""Read-only curated archive check; no solves or network operations."""
import argparse,ast,hashlib,json,re
from pathlib import Path
from PIL import Image
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args()
root=a.root.resolve();tag='session_20261031_gpu_design';cat=root/'catalog'/tag
patterns=[rb'-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----',rb'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b',rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',rb'https?://[^\s/@:]+:[^\s/@]+@',rb'(?:[?&](?:X-Amz-Signature|X-Goog-Signature|access_token|sig)=)[A-Za-z0-9%/+_-]{12,}']
rows=[]
for f in sorted(cat.glob('payload_files_*.json')):rows.extend(json.loads(f.read_text(encoding='utf-8')))
assert rows
for q in rows:
 f=root/q['path'];assert f.is_file() and f.stat().st_size==q['bytes']
 assert hashlib.sha256(f.read_bytes()).hexdigest()==q['sha256'],f
files=[]
for folder in (cat,root/'projects/magnet_3d/snapshots'/tag):
 for f in folder.rglob('*'):
  if not f.is_file():continue
  assert f.stat().st_size<=2*1024*1024,f
  data=f.read_bytes();suffix=f.suffix.lower()
  if suffix=='.png':
   with Image.open(f) as im:im.verify()
  else:
   assert not any(re.search(pattern,data,re.I) for pattern in patterns),f
   if suffix=='.py':ast.parse(data.decode('utf-8-sig'),filename=str(f))
   elif suffix=='.json':json.loads(data.decode('utf-8-sig'))
   elif suffix=='.jsonl':
    for line in data.decode('utf-8-sig').splitlines():
     if line.strip():json.loads(line)
  files.append(dict(path=f.relative_to(root).as_posix(),bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
summary=root/'projects/magnet_3d/snapshots'/tag/'NGsolve_fast/shift3mm_depth_sweep_design/output/SWEEP_SUMMARY.json'
s=json.loads(summary.read_text(encoding='utf-8'));assert s['complete'] and s['independent_checks_all_passed']
print(json.dumps(dict(passed=True,payload_hashes_checked=len(rows),all_scoped_files=len(files),bytes=sum(q['bytes'] for q in files),maximum_file_bytes=max(q['bytes'] for q in files),secret_pattern_findings=0,new_solves=0)))
