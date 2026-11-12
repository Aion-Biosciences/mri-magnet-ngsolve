"""Snapshot GUI/solver development and lightweight evidence; no FEM or Git calls.
Run only for a new frozen snapshot. Original data is read-only.
"""
from pathlib import Path
import ast,datetime,hashlib,json,os,re,shutil,sys
ROOT=Path(__file__).resolve().parents[2]
SOURCE=Path('C:/dev/NGsolve_fast')
SESSION='session_20261112_magnet_gui_solver'
CAT=ROOT/'catalog'/SESSION
SNAP=ROOT/'projects/magnet_3d/snapshots'/SESSION
PREVIOUS=ROOT/'catalog/session_20261109_magnet_gui/source_copies.json'
IGNORE_DIRS={'node_modules','__pycache__','.pytest_cache','logs','browser-profile'}
TEXT_EXT={'.py','.cpp','.json','.jsonl','.csv','.txt','.log','.ps1','.cmd','.sh','.js','.html','.css','.svg','.md'}
BINARY_EXT={'.png','.jpg','.jpeg','.ico'}
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def dump(p,v):
 p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')
def scan(p):
 if p.suffix.lower() in BINARY_EXT:return
 value=p.read_text(encoding='utf-8-sig')
 patterns={
  'private_key':r'-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----',
  'credential':r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{40,}|\bsk-(?:proj-)?[A-Za-z0-9_-]{30,}|\bxox[baprs]-[A-Za-z0-9-]{20,}',
  'url_credentials':r'https?://[^\s/@:]+:[^\s/@]+@',
  'signed_url':r'(?i)[?&](?:X-Amz-Signature|X-Goog-Signature|sig)=[a-zA-Z0-9%+/]{8,}',
  'transfer_identity':r'libfile_[a-zA-Z0-9]{8,}|file-service://[a-zA-Z0-9]',
  'literal_secret':r'''(?i)(?:api[_-]?key|access[_-]?token|auth[_-]?token|password|client[_-]?secret|aws_secret_access_key)\s*[:=]\s*["'][^"'\s]{12,}["']''',
 }
 hits=[k for k,v in patterns.items() if re.search(v,value)]
 assert not hits,(str(p),hits)
 if p.suffix=='.py':ast.parse(value,filename=str(p))
 if p.suffix=='.json':json.loads(value)
def main():
 assert not SNAP.exists(),'Never overwrite a frozen snapshot'
 selected={Path(r['source']) for r in read(PREVIOUS) if Path(r['source']).exists()}
 selected={p for p in selected if not IGNORE_DIRS.intersection(p.relative_to(SOURCE).parts)}
 for sub in ['gui','specs','template','profiles']:
  for base,dirs,files in os.walk(SOURCE/sub):
   dirs[:]=[d for d in dirs if d not in IGNORE_DIRS]
   selected.update(Path(base)/n for n in files if Path(n).suffix.lower() in TEXT_EXT|BINARY_EXT)
 for rel in ['Start_Magnet_GUI.cmd','AGENTS.md','requirements-cpu-reference.txt','environment_reference.json','tools/manage.py','acceleration/linux_python.sh']:
  selected.add(SOURCE/rel)
 for rid in ['opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1','opt_3mm6seg_raise_addlower_depth70_roi36_gpu_20261107_v1']:
  selected.update(p for p in (SOURCE/'runs'/rid/'code').iterdir() if p.is_file() and p.suffix in {'.py','.cpp','.json','.txt'} and ('roi40' in rid or p.name.startswith(('gpu_', 'cache_bddc', 'cudss_LICENSE'))))
 run_rows=[];inventories={}
 for run in sorted((SOURCE/'runs').glob('gui_*')):
  if not run.is_dir():continue
  status=read(run/'worker_status.json') if (run/'worker_status.json').exists() else {}
  state=status.get('status','diagnostic')
  assert state in {'completed','failed','cancelled','diagnostic'},(run.name,state)
  chosen=status.get('progress',{}).get('selected_evaluation')
  outputs=read(run/'output/gui_result.json') if (run/'output/gui_result.json').exists() else {}
  record=dict(run=run.name,worker_state=state,selected=chosen,mode=outputs.get('mode'),new_validation=False)
  if outputs:
   result=outputs['result'];opt=result.get('optimization',{})
   record.update(complete=result.get('complete'),nonlinear_relative_residual=result.get('nonlinear_relative_residual'),
     saved_state_residual=result.get('saved_state_nonlinear_relative_residual'),metrics=result.get('metrics'),
     optimizer_success=opt.get('success'),stop_reason=opt.get('stop_reason'),iterations=opt.get('iterations'),
     independent_verification='not_run',magnet_count=sum(b['role']=='magnet' for b in read(run/'output/project.json')['bodies']))
  inventory=[]
  for p in sorted(run.rglob('*')):
   if not p.is_file():continue
   assert not p.is_symlink() and p.resolve().is_relative_to(run.resolve())
   rel=p.relative_to(run);st=p.stat();digest=sha(p)
   assert (st.st_size,st.st_mtime_ns)==(p.stat().st_size,p.stat().st_mtime_ns)
   eligible=p.suffix in TEXT_EXT and '__pycache__' not in rel.parts
   if rel.parts[0] in {'cache','tmp','evaluations'}:eligible=False
   if p.name in {'heartbeat.json','worker_identity.json'}:eligible=False
   if p.name=='geometry_checks.json' and rel.parts[0]=='results' and rel.parts[1] not in {chosen,'eval_0001'}:eligible=False
   if eligible:selected.add(p)
   inventory.append(dict(path=rel.as_posix(),bytes=st.st_size,SHA256=digest,mtime_ns=st.st_mtime_ns,archived=eligible))
  inventories[run.name]=inventory
  record.update(source_files=len(inventory),source_bytes=sum(x['bytes'] for x in inventory))
  run_rows.append(record)
 # Confirm the exact copy plan before writing any snapshot data.
 plan=[]
 for p in sorted(selected):
  assert p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(SOURCE.resolve()),str(p)
  assert p.suffix.lower() in TEXT_EXT|BINARY_EXT or p.name=='.gitignore',p
  assert p.stat().st_size<=(5 if p.suffix.lower() in BINARY_EXT else 2)*1024**2,(str(p),p.stat().st_size)
  scan(p);st=p.stat()
  plan.append(dict(source=str(p),path=p.relative_to(SOURCE).as_posix(),bytes=st.st_size,SHA256=sha(p),mtime_ns=st.st_mtime_ns))
 for row in plan:
  p=Path(row['source']);dst=SNAP/'NGsolve_fast'/row['path']
  assert sha(p)==row['SHA256'] and p.stat().st_mtime_ns==row['mtime_ns'],str(p)
  dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
  assert sha(dst)==row['SHA256'];row['repository_path']=dst.relative_to(ROOT).as_posix()
 for rid,rows in inventories.items():
  for i in range(0,len(rows),500):dump(CAT/'inventories'/rid/f'files_{i//500:03}.json',dict(source_root=str(SOURCE/'runs'/rid),files=rows[i:i+500]))
 dump(CAT/'source_copies.json',plan)
 dump(CAT/'runs.json',run_rows)
 summary=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),source=str(SOURCE),payload_files=len(plan),payload_bytes=sum(r['bytes'] for r in plan),
   raw_run_files=sum(r['source_files'] for r in run_rows),raw_run_bytes=sum(r['source_bytes'] for r in run_rows),new_runs=len(run_rows),new_FEM_solves=0,
   source_preserved=True,excluded='Dependency caches, live control locks/heartbeats, compiled libraries, meshes/solutions, NPZ/NPY grids, full duplicate per-candidate CAD diagnostics. All remain in original folders.',
   limits='Snapshot is not a complete raw-data backup. Restore matching NPZ/field-state/GPU binaries from originals or rebuild before using those features. Historical GUI README still contains older viewer-only statements; SOLVER_GUIDE documents the newer solver.',
   saved_validation='Prior numerical, performance and UI validation retained as historical evidence; new archive checks are recorded separately.')
 dump(CAT/'preparation.json',summary);print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
