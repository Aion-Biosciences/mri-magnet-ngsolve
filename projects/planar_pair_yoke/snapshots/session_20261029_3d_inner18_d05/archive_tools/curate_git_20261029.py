from pathlib import Path
import ast, collections, datetime, hashlib, json, re, shutil, sys
W=Path(__file__).resolve().parent
ST=W/'git_archive_20261029'
UNIT='session_20261029_3d_inner18_d05'
CASES=[
'A80_main20x20_inner18_yoke12_3D_depth60_ROIz40_initial_20261029',
'A80_main20x20_inner18_yoke12_3Dopt_depth60_ROIz40_mean28_20261029',
'A80_main20x20_inner18_yoke12_3Dopt_depth60_ROIz35_mean28_fromz40_20261029',
'catalog_main20x20_3D_20261029','D05_axis_z30_50_20261029','gpu_handoff_build_20261029']
BASE='d490939dd2b64a6f2324ecf930247cc615903770'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,v):
 p.parent.mkdir(parents=True,exist_ok=True)
 p.write_text(v if isinstance(v,str) else json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def paths(v):
 if isinstance(v,dict):
  for k,x in v.items():
   if k=='source_folder' and isinstance(x,str):yield x
   yield from paths(x)
 elif isinstance(v,list):
  for x in v:yield from paths(x)
SELECT={};omitted=[];indexes={};special={}
def add(src,dst=None):
 src=Path(src);dst=dst or ('cases/'+src.relative_to(W).as_posix())
 assert src.is_file() and not src.is_symlink()
 SELECT[dst]=src
badnames=['private_library','library_helpers','library_mapping','xattrs','receipt','.pem','.key','__pycache__','.pyc','transport_ec2','read_compact.py','read_live.py','read_pipeline.py']
allowed={'.py','.json','.jsonl','.csv','.md','.txt','.log','.png','.pdf','.svg','.toml','.yml','.yaml','.sh','.ps1'}
def eligible(p):
 s=p.as_posix().lower()
 return p.suffix.lower() in allowed and p.stat().st_size<4*1024*1024 and not any(n in s for n in badnames)
for i,name in enumerate(CASES):
 root=W/name
 if i<3:
  E=root/'ec2_return'
  manifest=E/('return_sha256.json' if i==0 else 'archive_manifest.json')
  indexes[name]=load(manifest)
  add(manifest)
  finals=set()
  fv=root/'results/final_validation.json'
  if fv.exists():
   for f in paths(load(fv)):
    prefix='/mnt/ngsolve/experiments/'+name+'/'
    if f.startswith(prefix):finals.add(f[len(prefix):])
  for f in root.rglob('*'):
   if not f.is_file() or not eligible(f):continue
   rel=f.relative_to(root).as_posix();parts=rel.split('/')
   keep=False
   if len(parts)==1:keep=f.name.lower()=='completion.json'
   elif parts[0] in ['output','validation']:keep=True
   elif parts[0]=='migration':keep=f.name in ['completion_EBS_verified.json','postprocessing_z35_corrections_verified.json']
   elif parts[0]=='ec2_return':
    er='/'.join(parts[1:]);sub=parts[1]
    keep=sub in ['code','config','source','inputs_2d','results','validation','phase_archive','logs']
    if sub=='phase_archive' and any(t in parts for t in ['output','evaluations','baseline']):keep=f.suffix in ['.json','.csv']
    if len(parts)==2 and f.name in ['progress.jsonl','heartbeat.json','status.json','source_files_sha256.json','phase2_launch.json']:keep=True
    if sub=='baseline':keep=f.name in ['fit_result.json','request.json','result.json','case3d.json','axis.csv','geometry.json','Newton_history.json','settings.json']
    if sub=='evaluations':
     keep=f.name in ['fit_result.json','request.json']
     if any(er.startswith(ff+'/') for ff in finals):keep=f.suffix in ['.json','.csv','.log']
    if sub=='runs' and i==0:keep=f.suffix in ['.json','.csv','.log']
    if sub=='output' and not (root/'/'.join(parts[1:])).exists():keep=True
   if keep:add(f)
 elif i==3:
  for f in root.rglob('*'):
   if not f.is_file() or not eligible(f):continue
   rel=f.relative_to(root).as_posix()
   if f.name in ['main20x20_3D_catalog_DRAFT.pdf','review_page-1.png','review_text.txt','draft_review.json','pending.json','delivery_index.json']:continue
   add(f)
 elif i==4:
  for f in root.iterdir():
   if f.is_file() and eligible(f):add(f)
 else:
  for f in root.rglob('*'):
   if f.is_file() and eligible(f):add(f)
# Only immutable creation-time handoff records: never ingest ongoing GPU work.
T=Path('C:/dev/NGsolve_fast');cut=datetime.datetime(2026,10,29,11,41,tzinfo=datetime.timezone.utc).timestamp()
for rel in ['README.md','GPU_HANDOFF.md','completion.json','environment_reference.json','project.json','requirements-cpu-reference.txt','provenance/build_summary.json','provenance/portability_changes.diff','validation/project_audit.json','validation/TEST_REPORT.md','validation/instructions_review.json']:
 p=T/rel
 assert p.stat().st_mtime<=cut,('Creation record changed; do not ingest other task',rel)
 add(p,'handoff_creation_record/'+rel)
assert not ST.exists(),'Create a new archive; do not overwrite prior preparation'
ST.mkdir()
manifest=[];ext=collections.Counter();issues=[];texttotal=0
secret=[rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----',rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',rb'\bgh[pousr]_[A-Za-z0-9]{30,}\b',rb'\bgithub_pat_[A-Za-z0-9_]{40,}\b',rb'https?://[^\s/@:]+:[^\s/@]+@',rb'(?i)(?:authorization\s*:\s*bearer|x-amz-signature=|x-goog-signature=)']
for dst,src in sorted(SELECT.items()):
 data=src.read_bytes();h=hashlib.sha256(data).hexdigest();ext[src.suffix.lower()]+=1
 if src.suffix.lower() not in {'.png','.pdf'}:
  texttotal+=1
  for n,pat in enumerate(secret):
   if re.search(pat,data):issues.append({'path':str(src),'signature':n})
 if src.suffix=='.py':ast.parse(data.decode('utf-8-sig'),filename=str(src))
 if src.suffix=='.json':json.loads(data.decode('utf-8-sig'))
 if src.suffix=='.jsonl':
  for line in data.decode('utf-8-sig').splitlines():
   if line.strip():json.loads(line)
 target=ST/dst;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
 assert sha(target)==h and sha(src)==h
 manifest.append(dict(source=str(src),destination=dst,bytes=len(data),sha256=h))
assert not issues,json.dumps(issues)
# Raw original index: archive hashes are prior verified evidence, not a new heavy rehash.
for name in CASES:
 root=W/name;selected={p.resolve() for p in SELECT.values()};idx=indexes.get(name,{})
 for p in root.rglob('*'):
  if not p.is_file() or p.resolve() in selected:continue
  rel=p.relative_to(root).as_posix();low=rel.lower()
  if any(t in low for t in ['private_library','library_helpers','xattrs','receipt','upload','__pycache__','.pyc']):continue
  # Never retain transport helpers or credentials, even as publication payload.
  if p.suffix.lower() in ['.pem','.key'] or 'transport_ec2' in low:continue
  if rel.startswith('migration/') and p.suffix.lower() not in ['.zip']:continue
  key=rel.removeprefix('ec2_return/');entry=idx.get(key) if rel.startswith('ec2_return/') else None
  if isinstance(entry,dict) and 'sha256' in entry:
   h=entry['sha256'];basis='previous verified EC2 archive index; current size checked';assert p.stat().st_size==entry['bytes']
  else:
   h=sha(p);basis='SHA256 recomputed during this archive preparation'
  reason='raw FEM/dense arrays or duplicate archive' if p.suffix.lower() in ['.vol','.sol','.npz','.zip','.npy'] else 'superseded draft, duplicate, or nonessential runtime record'
  omitted.append(dict(case=name,path=rel,bytes=p.stat().st_size,sha256=h,hash_basis=basis,reason=reason))
write(ST/'SOURCE_MANIFEST.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),base_commit=BASE,remote='https://github.com/Aion-Biosciences/mri-magnet-ngsolve.git',source_file_count=len(manifest),source_bytes=sum(x['bytes'] for x in manifest),files=manifest))
with (ST/'RAW_ORIGINALS_INDEX.jsonl').open('w',encoding='utf-8') as f:
 for x in omitted:f.write(json.dumps(x,ensure_ascii=False)+'\n')
write(ST/'CASE_INDEX.json',[dict(case=n,source=str(W/n),role=('initial 3D evaluation; floor not yet set' if i==0 else 'validated 3D optimized case' if i<3 else 'catalog of 5 existing 3D designs' if i==3 else 'D05 saved-field axial postprocessing' if i==4 else 'creation-time handoff builder only; ongoing GPU work excluded'),files=sum('/'+n+'/' in '/'+x['destination'] for x in manifest)) for i,n in enumerate(CASES)])
write(ST/'IMPORT_VERIFICATION.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),selected_files=len(manifest),bytes=sum(x['bytes'] for x in manifest),extensions=dict(ext),source_and_copy_SHA256_match=True,secret_signature_hits=issues,python_AST=ext['.py'],JSON_parsed=ext['.json'],originals_preserved=True,heavy_data_new_hash_vs_prior_archive_evidence='See each RAW_ORIGINALS_INDEX entry; no unsupported fresh verification claim',new_FEM_solves=0))
print(json.dumps(dict(selected_files=len(manifest),bytes=sum(x['bytes'] for x in manifest),extensions=dict(ext),raw_index_entries=len(omitted),raw_index_bytes=(ST/'RAW_ORIGINALS_INDEX.jsonl').stat().st_size,secret_hits=issues),indent=2))
