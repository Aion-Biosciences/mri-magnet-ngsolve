import ast,hashlib,json,re,tarfile
from pathlib import Path
P=Path(__file__).resolve().parents[1];A=P/'artifacts/lambda104_readonly_20261103'
N='opt_outer5_lower1_depth104_z40_a100_20261103_v1';R=P/'runs'/N
files=[]
for directory in ('code','config','source','validation','inputs_2d'):
 for p in (R/directory).rglob('*'):
  if p.is_file() and p.suffix not in ('.pyc','.so') and '__pycache__' not in p.parts:
   assert p.stat().st_size<5*1024**2,(p,p.stat().st_size)
   files.append(p)
files += [R/'linux_python.sh']+list((P/'outer5_lower1_depth104_z40_a100_design').glob('*.py'))
manifest={}
for p in files:
 raw=p.read_bytes();rel=p.relative_to(P).as_posix()
 assert not any(q in rel.lower() for q in ('.pem','library','identity','credential','secret'))
 if p.suffix in ('.py','.json','.sh','.txt','.md','.cpp','.hpp','.h'):
  text=raw.decode('utf-8-sig');assert not re.search(r'-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}',text),rel
 if p.suffix=='.py':ast.parse(raw.decode('utf-8-sig'))
 manifest[rel]={'size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
path=A/'project_bundle_v1.tar.gz';assert not path.exists()
with tarfile.open(path,'w:gz') as tar:
 for p in files:tar.add(p,arcname=p.relative_to(P).as_posix(),recursive=False)
report={'target':'ubuntu@129.213.22.169:/home/ubuntu/ngsolve_fast_104_20261103/project','files':manifest,'file_count':len(files),'total_file_bytes':sum(r['size'] for r in manifest.values()),'bundle_bytes':path.stat().st_size,'bundle_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'excluded':['private keys/authentication','Library metadata','unrelated projects','compiled Deer binaries','raw fields']}
(A/'transfer_manifest.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({k:v for k,v in report.items() if k!='files'}))
