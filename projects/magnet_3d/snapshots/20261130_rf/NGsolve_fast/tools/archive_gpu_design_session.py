"""Prepare a curated local Git archive only after all requested conditions finish.

No Git, network, solver, deletion or writes outside this workspace.
Large/raw originals stay in place; every nonsensitive source gets SHA256.
"""
import ast, csv, hashlib, json, re, shutil
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
from PIL import Image

P=Path(__file__).resolve().parents[1]
TAG='session_20261031_gpu_design'
OUT=P/'artifacts'/('github_'+TAG)
SNAP=Path('projects/magnet_3d/snapshots')/TAG/'NGsolve_fast'
CAT=Path('catalog')/TAG
MAX=2*1024*1024
read=lambda p:json.loads(p.read_text(encoding='utf-8'))
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(2**20),b''):h.update(b)
 return h.hexdigest()
def write(rel,v):
 p=OUT/rel;p.parent.mkdir(parents=True,exist_ok=True)
 p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')

summaries=[]
for depth in (60,80,100):
 r=P/'runs'/f'opt_shift3mm_depth{depth}_z40_20261031_v1'
 s=read(r/'output/FINAL_SUMMARY.json')
 assert s['complete'] and read(r/'validation/deliverables_QA.json')['passed']
 assert read(r/'validation/job_completion.json')['all_execution_jobs_finished']
 summaries.append(s)
assert read(P/'shift3mm_depth_sweep_design/output/SWEEP_SUMMARY.json')['complete']
assert not OUT.exists(), 'Never overwrite an archive staging directory'
OUT.mkdir(parents=True)

patterns=[('private_key',rb'-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----'),
 ('github_token',rb'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b'),
 ('aws_access_key',rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b'),
 ('credential_url',rb'https?://[^\s/@:]+:[^\s/@]+@'),
 ('signed_url',rb'(?:[?&](?:X-Amz-Signature|X-Goog-Signature|access_token|sig)=)[A-Za-z0-9%/+_-]{12,}'),
 ('secret_assignment',rb'(?i)(?:api[_-]?key|client[_-]?secret|access[_-]?token|password)\s*[=:]\s*[\"\x27][A-Za-z0-9_+/=-]{20,}[\"\x27]')]
suffixes={'.py','.cpp','.cu','.cuh','.h','.hpp','.cmake','.sh','.ps1','.json','.jsonl','.csv','.tsv','.md','.txt','.yaml','.yml','.toml','.log','.png','.svg'}
skip_parts={'.git','.aws','.codex','.venv','__pycache__','.cache','.mplconfig','node_modules'}
records=[];payload=[];formats=Counter();omissions=Counter();issues=[]
for f in sorted(P.rglob('*')):
 if not f.is_file() or f.is_relative_to(OUT):continue
 rel=f.relative_to(P);parts=rel.parts;lower=f.name.lower()
 if f.suffix.lower() in {'.pem','.key','.pfx','.p12'} or lower=='.env' or any(q in skip_parts or q.startswith('.library') for q in parts) or any(q in lower for q in ('receipt','credential','secret','token','upload_request','upload_response')):
  omissions['credential_or_environment_path_excluded']+=1;continue
 size=f.stat().st_size;digest=sha(f)
 reason=None
 if f.suffix.lower() not in suffixes:reason='raw/binary/runtime original retained locally'
 elif size>MAX:reason='exceeds 2 MiB curated-file limit; original retained locally'
 elif 'evaluations' in parts and f.name not in {'fit_result.json','gradient.json','failure.json','symmetry_checks.jsonl'} and 'diagnostics' not in parts:
  reason='intermediate duplicate; original retained locally'
 elif 'ipc' in parts or lower in {'heartbeat.json','status.json'}:reason='transient progress; final summaries retained'
 elif any('library_helper' in q.lower() for q in parts):reason='Library helper excluded'
 data=None
 if reason is None:
  data=f.read_bytes()
  if f.suffix.lower()!='.png':
   found=[name for name,pattern in patterns if re.search(pattern,data,re.I)]
   if found:reason='credential-pattern content excluded: '+','.join(found)
 record=dict(source_path=str(f),relative_path=rel.as_posix(),bytes=size,sha256=digest,disposition=reason or 'copied unchanged')
 records.append(record)
 if reason:omissions[reason]+=1;continue
 dest=OUT/SNAP/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(f,dest)
 assert sha(dest)==digest
 suffix=f.suffix.lower()
 try:
  if suffix=='.py':ast.parse(data.decode('utf-8-sig'),filename=str(rel));formats['python_AST']+=1
  elif suffix=='.json':json.loads(data.decode('utf-8-sig'));formats['JSON']+=1
  elif suffix=='.jsonl':
   for line in data.decode('utf-8-sig').splitlines():
    if line.strip():json.loads(line)
   formats['JSONL']+=1
  elif suffix=='.png':
   with Image.open(dest) as im:im.verify()
   formats['PNG']+=1
 except Exception as e:issues.append(dict(path=rel.as_posix(),error=str(e)))
 payload.append(dict(path=(SNAP/rel).as_posix(),bytes=size,sha256=digest,source_path=str(f)))
 if len(records)%1000==0:print(json.dumps(dict(inventoried=len(records),copied=len(payload))),flush=True)

# Bounded shards keep both inventory and payload index below the file limit.
for name,rows in [('source_inventory',records),('payload_files',payload)]:
 for i in range(0,len(rows),500):write(CAT/f'{name}_{i//500:03d}.json',rows[i:i+500])
report=dict(prepared_utc=datetime.now(timezone.utc).isoformat(),source_root=str(P),archive_tag=TAG,
 target_private_repository='Aion-Biosciences/mri-magnet-ngsolve',source_files_hashed=len(records),
 source_bytes=sum(q['bytes'] for q in records),payload_files=len(payload),payload_bytes=sum(q['bytes'] for q in payload),
 format_checks=dict(formats),issues=issues,omissions=dict(omissions),all_copies_byte_identical=True,
 original_files_modified=False,new_numerical_solves=False,git_actions_performed=False,secret_pattern_exclusions_disclosed=True)
write(CAT/'preparation.json',report)
assert not issues,issues
lines=['# GPU acceleration and segmented magnet design archive','',
 'Private repository: Aion-Biosciences/mri-magnet-ngsolve. Authorized session archive, covering work across date boundaries.',
 'The NGsolve_fast tree is frozen evidence. Do not execute writers inside this snapshot. Copy it to a new workspace and prepare unique runs with tools/manage.py.',
 'Original local workspace: C:\\dev\\NGsolve_fast. SHA256/size/path and inclusion disposition are in catalog/'+TAG+'/source_inventory_*.json.',
 'Large meshes, saved fields, arrays, compiled libraries and other omitted originals remain local; this Git archive is not their full backup.',
 'CUDA/cuDSS extension source, run-local code/configuration, physical model, bounds, diagnostics, validation records, images and result tables are retained. See NGsolve_fast/GPU_HANDOFF.md and each design driver README for runtime/build/reproduction details.',
 '', '## Scope', '',
 'GPU assembly/BDDC/reuse benchmarks and optimizer validation; 3 segments at depth60; 5 segments at depth60/80; ROI z35 to z40; fixed +z2mm shift of all six 3x3mm inner parent magnets at depths60/80/100.',
 'The three shifted conditions share the same initial28 angles, full15x10x3mm ellipsoid ROI centered at(0,0,40)mm and lambda4.562227340614752e-5. Raw RMS includes the fitted gradient; the optimized objective remains detrended variance/mean squared plus the weighted squared3D gradient.',
 '', '| Depth mm | Initial raw ppm | Final raw ppm | Final mean mT | Final gradient T/m | Iterations | Stop |', '|---:|---:|---:|---:|---:|---:|---|']
for s in summaries:
 m=s['final_p4'];lines.append(f"| {s['depth_mm']:g} | {s['initial']['total_RMS_ppm']:.3f} | {m['total_RMS_ppm']:.3f} | {m['mean_mT']:.6f} | {m['gradient_norm_T_m']:.6f} | {s['iterations']} | {s['termination']['reason']} |")
lines += ['', 'All adopted final fields passed independent cold/p5/outer-boundary/ROI checks. Numerical stops and iteration limits are not convergence certificates. The60mm trial13 was rejected by the unchanged1e-12 symmetry guard; its saved matrix confirms input BDDC coarse nonsymmetry before cuDSS factorization, while upstream root cause remains unresolved.',
 'See NGsolve_fast/shift3mm_depth_sweep_design/output/ for the matched comparison and each run/output/ for figures and tables. Prior scientific results and source bytes remain unchanged. Credentials, authentication receipts and environment caches are excluded. No repository visibility/permission changes or force push are part of this archive.','']
readme=OUT/SNAP.parent/'README.md';readme.write_text('\n'.join(lines),encoding='utf-8')
print(json.dumps(report),flush=True)
