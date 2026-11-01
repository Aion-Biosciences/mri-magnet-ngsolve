"""Curate only the authorized depth62/outer3/slit session after completion.

Prepare and verify in NGsolve_fast. Installation is additive into the existing
private-repository checkout and must run through its normal permission path.
This program never invokes Git, the network or any numerical solver.
"""
import argparse,ast,hashlib,json,re,shutil
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from PIL import Image
P=Path(__file__).resolve().parents[1];TAG='session_20261101_outer3_depth62'
RUN='opt_outer3_slit_depth62_z36_20261101_v1';R=P/'runs'/RUN
STAGE=P/'artifacts'/('github_'+TAG);SNAP=Path('projects/magnet_3d/snapshots')/TAG/'NGsolve_fast';CAT=Path('catalog')/TAG
LIMIT=2*1024*1024
PATTERNS=[rb'-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----',
 rb'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b',rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',
 rb'https?://[^\s/@:]+:[^\s/@]+@',rb'(?:[?&](?:X-Amz-Signature|X-Goog-Signature|access_token|sig)=)[A-Za-z0-9%/+_-]{12,}',
 rb'(?i)(?:api[_-]?key|client[_-]?secret|access[_-]?token|password)\s*[=:]\s*["\x27][A-Za-z0-9_+/=-]{20,}["\x27]']
SUFFIXES={'.py','.cpp','.cu','.cuh','.h','.hpp','.cmake','.sh','.ps1','.json','.jsonl','.csv','.tsv','.md','.txt','.yaml','.yml','.toml','.log','.png','.svg','.step','.brep'}
SKIP={'.git','.aws','.codex','.venv','__pycache__','.cache','.mplconfig','node_modules'}
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(2**20),b''):h.update(b)
 return h.hexdigest()
def write(p,v):
 p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf8')
def check_file(f):
 data=f.read_bytes();assert len(data)<=LIMIT,f
 if f.suffix.lower()=='.png':
  with Image.open(f) as im:im.verify()
 else:
  assert not any(re.search(pattern,data,re.I) for pattern in PATTERNS),'Secret pattern: '+str(f)
  if f.suffix=='.py':ast.parse(data.decode('utf-8-sig'),filename=str(f))
  elif f.suffix=='.json':json.loads(data.decode('utf-8-sig'))
  elif f.suffix=='.jsonl':
   for line in data.decode('utf-8-sig').splitlines():
    if line.strip():json.loads(line)
 return len(data)
def verify(root):
 rows=[]
 for f in sorted((root/CAT).glob('payload_files_*.json')):rows.extend(read(f))
 assert rows
 for q in rows:
  f=root/q['path'];assert f.stat().st_size==q['bytes'] and sha(f)==q['sha256'],q['path']
 files=[f for base in (root/CAT,root/SNAP.parent) for f in base.rglob('*') if f.is_file()]
 sizes=[check_file(f) for f in files]
 summary=read(root/SNAP/'runs'/RUN/'output/FINAL_SUMMARY.json');assert summary['complete']
 assert (root/SNAP/'runs'/RUN/'output/REPORT_ja.md').is_file()
 out=dict(passed=True,payload_files=len(rows),all_files=len(files),bytes=sum(sizes),maximum_file_bytes=max(sizes),secret_findings=0)
 print(json.dumps(out));return out
def prepare():
 s=read(R/'output/FINAL_SUMMARY.json');assert s['complete']
 assert read(R/'validation/deliverables_QA.json')['passed'] and read(R/'validation/job_completion.json')['all_execution_jobs_finished']
 assert (R/'output/REPORT_ja.md').is_file() and not STAGE.exists()
 roots=[P/'runs'/n for n in ('opt_outer3_depth62_z36_20261101_v1','opt_outer3_depth62_z36_20261101_v2',RUN)]
 roots += [P/d for d in ('outer3_depth62_z36_design','outer3_depth62_z36_design_v2','outer3_slit_depth62_z36_design')]
 files={f for root in roots for f in root.rglob('*') if f.is_file()}
 files.update(P/f for f in ('AGENTS.md','GPU_HANDOFF.md','tools/manage.py','tools/prepare_setup_optimization.py','tools/stop_outer3_v2_for_slit.py'))
 # Only the exact prior input/verification evidence needed for this study.
 base=P/'runs/opt_shift3mm_depth60_z36_20261101_v1'
 for f in ('config/experiment.json','config/geometry_template.json','results/selected_candidate.json','results/endpoint_cold/endpoint.json',
           'results/endpoint_cold/case3d.json','independent_checks/results.json','output/FINAL_SUMMARY.json','validation/deliverables_QA.json'):
  files.add(base/f)
 records=[];payload=[];omissions=Counter();formats=Counter();STAGE.mkdir(parents=True)
 for f in sorted(files):
  assert f.is_relative_to(P) and f.is_file(),str(f)
  rel=f.relative_to(P);parts=rel.parts;lower=f.name.lower()
  if f.suffix.lower() in {'.pem','.key','.pfx','.p12'} or lower=='.env' or any(q in SKIP or q.startswith('.library') for q in parts) or any(q in lower for q in ('receipt','credential','secret','token','upload_request','upload_response')):
   omissions['credential/environment path excluded']+=1;continue
  size=f.stat().st_size;digest=sha(f);reason=None
  if f.suffix.lower() not in SUFFIXES:reason='raw/binary/runtime original retained locally'
  elif size>LIMIT:reason='exceeds 2MiB per-file archive limit; retained locally'
  elif any(q in ('ipc','cache','tmp') for q in parts) or lower in ('heartbeat.json','status.json','active.lock'):reason='transient progress/cache retained locally'
  elif 'evaluations' in parts and f.name not in {'fit_result.json','gradient.json','failure.json','worker_code_manifest.json','request.json','symmetry_checks.jsonl'} and 'diagnostics' not in parts:reason='intermediate duplicate retained locally'
  elif any(q in ('baseline','initial_evaluation') for q in parts) and any(q in ('code','inputs_2d') for q in parts):reason='worker code duplicate retained locally; run code archived'
  elif 'source' in parts and f.name not in ('initial_depth60_z36.json','initial_depth60_z36_validated.json','README_CURRENT_SOURCE.txt'):reason='historical preparation provenance retained locally; active initial source archived'
  if reason is None:
   data=f.read_bytes()
   if f.suffix.lower()!='.png' and any(re.search(pattern,data,re.I) for pattern in PATTERNS):reason='credential-pattern content excluded'
  records.append(dict(source_path=str(f),relative_path=rel.as_posix(),bytes=size,sha256=digest,disposition=reason or 'copied unchanged'))
  if reason:omissions[reason]+=1;continue
  target=STAGE/SNAP/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(f,target)
  assert sha(target)==digest;check_file(target);formats[f.suffix.lower()]+=1
  payload.append(dict(path=(SNAP/rel).as_posix(),bytes=size,sha256=digest,source_path=str(f)))
 for title,rows in [('source_inventory',records),('payload_files',payload)]:
  for i in range(0,len(rows),500):write(STAGE/CAT/f'{title}_{i//500:03d}.json',rows[i:i+500])
 report=dict(prepared_utc=datetime.now(timezone.utc).isoformat(),target_private_repository='Aion-Biosciences/mri-magnet-ngsolve',
  scope='Depth62 outer3 continuous-yoke v1 invalid,v2 stopped and localized bottom-connected slit study; exact depth60z36 initial evidence only.',
  source_files_hashed=len(records),source_bytes=sum(q['bytes'] for q in records),payload_files=len(payload),payload_bytes=sum(q['bytes'] for q in payload),
  formats=dict(formats),omissions=dict(omissions),all_copies_byte_identical=True,raw_originals_retained_locally=True,
  new_field_solves=0,git_actions_performed=False,unrelated_studies_included=False)
 write(STAGE/CAT/'preparation.json',report)
 title=STAGE/SNAP.parent/'README.md'
 title.write_text('# Depth 62 mm / three outer angles / bottom-connected slit study\n\n'
  'Frozen private archive. Never execute writers inside this snapshot. Copy the required sources to a separate workspace and prepare a unique run.\n\n'
  f'Authoritative adopted slit study: [Japanese calculation report](NGsolve_fast/runs/{RUN}/output/REPORT_ja.md).\n\n'
  'The first continuous-yoke v1 is invalid due to a mirror-boundary defect. Continuous-yoke v2 stopped on the unchanged numerical symmetry guard; its outer-boundary check was interrupted by the user switching to slits. Neither optimized candidate initializes the slit study.\n\n'
  'Large meshes,fields,arrays and compiled libraries remain at C:\\dev\\NGsolve_fast. SHA256,size,local path and disposition are indexed under catalog/'+TAG+'/source_inventory_*.json. Git is not a complete backup of those originals.\n\n'
  'Scope is limited to this authorized depth62 session and its exact validated initial source. Repository visibility/permissions and unrelated studies are unchanged.\n',encoding='utf8')
 verify(STAGE);print(json.dumps(report))
def install(repo):
 repo=repo.resolve();assert repo==Path('C:/dev/ngsolve-magnet-design').resolve()
 verify(STAGE)
 for rel in (SNAP.parent,CAT):assert not (repo/rel).exists(),'Refuse overwrite: '+str(repo/rel)
 for rel in (SNAP.parent,CAT):shutil.copytree(STAGE/rel,repo/rel)
 verify(repo)
 print(json.dumps(dict(installed_additive=True,prefixes=[str(SNAP.parent),str(CAT)],git_actions_performed=False)))
p=argparse.ArgumentParser();group=p.add_mutually_exclusive_group(required=True)
group.add_argument('--prepare',action='store_true');group.add_argument('--verify-root',type=Path);group.add_argument('--install',type=Path)
a=p.parse_args()
if a.prepare:prepare()
elif a.verify_root:verify(a.verify_root)
else:install(a.install)
