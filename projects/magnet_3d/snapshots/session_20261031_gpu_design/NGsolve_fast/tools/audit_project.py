"""Inspect portable project content. Optional original comparison requires source access."""
from pathlib import Path
import json,hashlib,re,ast,argparse,datetime
R=Path(__file__).resolve().parents[1]
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--verify-originals',action='store_true');a=ap.parse_args()
 records=json.loads((R/'provenance/copied_originals.json').read_text(encoding='utf8'))
 for row in records:
  p=R/row['destination'];assert p.stat().st_size==row['bytes'] and sha(p)==row['sha256'],row['destination']
  if a.verify_originals:assert sha(Path(row['source']))==row['sha256'],row['source']
 syntax=0;external=[];secrets=[];forbidden=[];files=[]
 for p in R.rglob('*'):
  if not p.is_file() or '__pycache__' in p.parts:continue
  rel=p.relative_to(R).as_posix();files.append((rel,p.stat().st_size))
  if p.suffix.lower() in ['.pem','.key'] or any(x in p.parts for x in ['.ssh','.aws','private_library_helpers']):forbidden.append(rel)
  if p.suffix in ['.py','.json','.txt','.md','.csv','.diff']:
   s=p.read_text(encoding='utf8')
   if re.search(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|AKIA[A-Z0-9]{16}|ghp_[A-Za-z0-9]{30,}',s):secrets.append(rel)
   if p.suffix=='.py':
    ast.parse(s);syntax+=1
    if rel.startswith(('template/','tools/')) and re.search(r'C:[/\\]|'+'/mnt/'+'ngsolve|/home/'+'ec2-user',s):external.append(rel)
 assert not external,external
 assert not secrets,secrets
 assert not forbidden,forbidden
 out=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),copied_originals_verified=len(records),source_originals_rechecked=a.verify_originals,syntax_files=syntax,active_code_old_absolute_path_hits=external,credential_pattern_hits=secrets,forbidden_files=forbidden,total_files=len(files),total_bytes=sum(v for _,v in files),new_FEM_solves=0)
 (R/'validation').mkdir(exist_ok=True)
 (R/'validation/project_audit.json').write_bytes(json.dumps(out,indent=2).encode('utf8'));print(json.dumps(out,indent=2))
if __name__=='__main__':main()
