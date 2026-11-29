"""Curated additive archive for the explicitly authorized 2026-11-02 session.

No solver or network calls. Original scientific files remain untouched.
Only install writes outside NGsolve_fast, into the exact existing archive repo.
"""
import argparse,ast,csv,difflib,hashlib,json,re,shutil,os
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from PIL import Image
from pypdf import PdfReader
P=Path(__file__).resolve().parents[1];TAG='session_20261102_segmented_outer20'
STAGE=P/'artifacts'/('github_'+TAG);SNAP=Path('projects/magnet_3d/snapshots')/TAG/'NGsolve_fast';CAT=Path('catalog')/TAG
BASE='e330e93586e23e268260019e229e1de5f701ab80'
RUNS=['opt_outer3_slit_depth62_z32_20261102_v1','opt_outer2_lower1_depth62_z50_20261102_v1','opt_outer2_lower1_depth62_z50_20261102_v2','opt_outer2_lower1_depth62_z40_20261102_v1']
DESIGNS=['outer3_slit_depth62_z32_design','outer2_lower1_depth62_z50_design','outer2_lower1_depth62_z50_boundary_design','outer2_lower1_depth62_z40_design']
PLOTDIRS=['artifacts/axis_z50_20261102_v1','artifacts/axis_z40_20261102_v1','catalog/outer20_segmented_20261102_v1']
SUFFIXES={'.py','.cpp','.cu','.cuh','.h','.hpp','.cmake','.sh','.ps1','.json','.jsonl','.csv','.tsv','.md','.txt','.yaml','.yml','.toml','.log','.png','.svg','.step','.brep','.pdf'}
SKIP={'.git','.aws','.codex','.venv','__pycache__','.cache','.mplconfig','node_modules'}
SECRET=[rb'-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----',rb'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b',rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',rb'https?://[^\s/@:]+:[^\s/@]+@',rb'(?:[?&](?:X-Amz-Signature|X-Goog-Signature|access_token|sig)=)[A-Za-z0-9%/+_-]{12,}',rb'(?i)(?:api[_-]?key|client[_-]?secret|access[_-]?token|password)\s*[=:]\s*["\x27][A-Za-z0-9_+/=-]{20,}["\x27]']
LIBID=re.compile(rb'\b(?:libfile|libdir|file)_[0-9a-f]{24,}\b')
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(2**20),b''):h.update(b)
 return h.hexdigest()
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
def check(f):
 b=f.read_bytes();suffix=f.suffix.lower()
 assert len(b)<=10*1024*1024,f
 if suffix=='.png':
  with Image.open(f) as im:im.verify()
 elif suffix=='.pdf':
  pdf=PdfReader(f);assert len(pdf.pages)>0
  b='\n'.join(p.extract_text() or '' for p in pdf.pages).encode('utf8')
 elif suffix=='.npz':return
 elif suffix=='.py':ast.parse(b.decode('utf-8-sig'),filename=str(f))
 elif suffix=='.json':json.loads(b.decode('utf-8-sig'))
 elif suffix=='.jsonl':
  for line in b.decode('utf-8-sig').splitlines():
   if line.strip():json.loads(line)
 if suffix!='.png':
  assert not any(re.search(p,b,re.I) for p in SECRET),('secret',str(f))
  assert not LIBID.search(b),('Library internal ID',str(f))
def verify(root):
 rows=[]
 for f in sorted((root/CAT).glob('payload_files_*.json')):rows+=read(f)
 assert rows
 for r in rows:
  f=root/r['path'];assert f.is_file() and f.stat().st_size==r['bytes'] and sha(f)==r['sha256'],r['path'];check(f)
 files=[f for rel in (SNAP.parent,CAT) for f in (root/rel).rglob('*') if f.is_file()]
 for f in files:check(f)
 for name in [RUNS[0],RUNS[2],RUNS[3]]:
  s=read(root/SNAP/'runs'/name/'output/FINAL_SUMMARY.json');assert s['complete'] and s['independent_checks']['accepted'] and not s['termination']['optimizer_success']
 assert len(PdfReader(root/SNAP/'catalog/outer20_segmented_20261102_v1/output/pdf/segmented_outer20_design_catalog.pdf').pages)==13
 out={'passed':True,'payload_files':len(rows),'all_scoped_files':len(files),'bytes':sum(f.stat().st_size for f in files),'maximum_file_bytes':max(f.stat().st_size for f in files),'secret_findings':0,'Library_internal_IDs':0,'new_solves':0}
 print(json.dumps(out),flush=True);return out
def prepare():
 assert not STAGE.exists(),'Refuse to overwrite staging'
 for name in [RUNS[0],RUNS[2],RUNS[3]]:
  r=P/'runs'/name;s=read(r/'output/FINAL_SUMMARY.json');assert s['complete'] and s['independent_checks']['accepted']
  assert read(r/'validation/job_completion.json')['all_execution_jobs_finished']
 assert read(P/'catalog/outer20_segmented_20261102_v1/visual_QA.json')['passed']
 roots=[P/'runs'/r for r in RUNS]+[P/r for r in DESIGNS+PLOTDIRS]
 files={f for r in roots for f in r.rglob('*') if f.is_file()}
 for r in ['AGENTS.md','GPU_HANDOFF.md','tools/manage.py','tools/prepare_setup_optimization.py','tools/archive_20261102_segmented_outer20.py','tools/check_20261102_static.py','tools/audit_20261102_staged.py']:files.add(P/r)
 # The prior exact starting state is small evidence, not another historical run copy.
 prior=P/'runs/opt_shift3mm_depth60_z36_20261101_v1'
 for r in ['config/experiment.json','config/geometry_template.json','results/selected_candidate.json','output/FINAL_SUMMARY.json']:files.add(prior/r)
 records=[];payload=[];omit=Counter();formats=Counter();redactions=[];STAGE.mkdir(parents=True)
 for index,f in enumerate(sorted(files)):
  rel=f.relative_to(P);parts=rel.parts;low=f.name.lower();suffix=f.suffix.lower()
  if suffix in {'.pem','.key','.pfx','.p12'} or low=='.env' or any(x in SKIP or x.lower().startswith('.library') for x in parts) or any(x in low for x in ['library','receipt','credential','upload','download','identity','xattrs','create_result','metadata_result']):
   omit['credentials, Library bookkeeping or environment excluded without reading']+=1;continue
  if any(x in ('ipc','cache','tmp') for x in parts) or suffix in {'.begin','.end'} or low in {'heartbeat.json','status.json','active.lock','completion.json','delivery_completion.json'}:
   omit['transient progress/cache/delivery bookkeeping excluded']+=1;continue
  size=f.stat().st_size;digest=sha(f);reason=None
  plot=(rel.as_posix().startswith('catalog/outer20_segmented_20261102_v1/') or rel.as_posix().startswith('artifacts/axis_'))
  if suffix not in SUFFIXES and not (suffix=='.npz' and plot):reason='raw/binary/runtime original retained locally with SHA256'
  elif size>(10*1024*1024 if suffix=='.pdf' or (suffix=='.npz' and plot) else 2*1024*1024):reason='exceeds curated per-file limit; original retained locally with SHA256'
  elif 'evaluations' in parts and f.name not in {'fit_result.json','gradient.json','failure.json','worker_code_manifest.json','request.json','symmetry_checks.jsonl'} and 'diagnostics' not in parts:reason='intermediate duplicate; canonical code and final fields indexed separately'
  elif any(x in ('baseline','initial_evaluation','boundary_fd') for x in parts) and any(x in ('code','inputs_2d') for x in parts):reason='worker source duplicate; canonical run code retained'
  b=None;original_count=0
  if reason is None:
   b=f.read_bytes()
   if suffix not in {'.png','.pdf','.npz'}:
    if any(re.search(p,b,re.I) for p in SECRET):reason='credential-pattern content excluded'
    else:b,original_count=LIBID.subn(b'REDACTED_LIBRARY_IDENTIFIER',b)
  rec={'source_relative_path':rel.as_posix(),'local_source_root':'C:/dev/NGsolve_fast','bytes':size,'sha256':digest,'disposition':reason or ('Library IDs redacted in archive copy only' if original_count else 'copied unchanged')};records.append(rec)
  if reason:omit[reason]+=1;continue
  dst=STAGE/SNAP/rel;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(b);check(dst);formats[suffix]+=1
  outsha=sha(dst);payload.append({'path':(SNAP/rel).as_posix(),'source_relative_path':rel.as_posix(),'bytes':dst.stat().st_size,'sha256':outsha,'original_sha256':digest})
  if original_count:redactions.append({'path':rel.as_posix(),'replacements':original_count,'source_sha256':digest,'archive_sha256':outsha})
  if len(records)%1000==0:print(json.dumps({'inventoried':len(records),'copied':len(payload)}),flush=True)
 # Reviewable code deltas; paths do not expose unrelated projects.
 code_pairs=[('slit_z36_to_z32','opt_outer3_slit_depth62_z36_20261101_v1',RUNS[0]),('z32_to_lower1_z50',RUNS[0],RUNS[1]),('boundary_recovery_v1_to_v2',RUNS[1],RUNS[2]),('z50_to_z40',RUNS[2],RUNS[3])]
 changes=[]
 for label,old,new in code_pairs:
  before=P/'runs'/old/'code';after=P/'runs'/new/'code';lines=[];changed=[]
  for f in sorted(after.glob('*.py')):
   prev=before/f.name;aa=prev.read_text(encoding='utf-8-sig') if prev.exists() else '';bb=f.read_text(encoding='utf-8-sig')
   if aa==bb:continue
   changed.append(f.name);lines+=difflib.unified_diff(aa.splitlines(True),bb.splitlines(True),fromfile=f'{old}/code/{f.name}',tofile=f'{new}/code/{f.name}',n=3)
  out=STAGE/CAT/'code_changes'/f'{label}.diff';out.parent.mkdir(parents=True,exist_ok=True);out.write_text(''.join(lines),encoding='utf8');changes.append({'transition':label,'changed_python_files':changed})
 for title,rows in [('source_inventory',records),('payload_files',payload)]:
  for i in range(0,len(rows),400):write(STAGE/CAT/f'{title}_{i//400:03d}.json',rows[i:i+400])
 report={'utc':datetime.now(timezone.utc).isoformat(),'target_private_repository':'Aion-Biosciences/mri-magnet-ngsolve','base_commit':BASE,'source_files_hashed':len(records),'source_bytes':sum(r['bytes'] for r in records),'payload_files':len(payload),'payload_bytes':sum(r['bytes'] for r in payload),'formats':dict(formats),'omissions':dict(omit),'redactions':redactions,'code_transitions':changes,'new_solves':0,'originals_modified':False,'scope':'ROI32 slit30, lower1/29-variable ROI50 v1-v2 and ROI40, boundary sensitivities, axis plots, 13-page catalog','file_size_policy':'2 MiB general; explicitly requested final PDFs and reproducible compact plot NPZs up to 10 MiB. Full mesh/potential/ROI worker arrays remain local.'}
 write(STAGE/CAT/'preparation.json',report)
 write(STAGE/CAT/'new_static_verification.json',read(P/'artifacts/session_20261102_static_check.json'))
 readme='''# 2026-11-02: segmented outer magnets, ROI studies and catalog

Private archive for Aion-Biosciences/mri-magnet-ngsolve. Frozen evidence: never run writers inside this snapshot. Copy the required sources to a separate workspace and prepare unique runs.

## Start here

- [13-page Japanese design catalog](NGsolve_fast/catalog/outer20_segmented_20261102_v1/output/pdf/segmented_outer20_design_catalog.pdf)
- [Catalog comparison CSV](NGsolve_fast/catalog/outer20_segmented_20261102_v1/comparison.csv)
- [ROI32 calculation report](NGsolve_fast/runs/opt_outer3_slit_depth62_z32_20261102_v1/output/REPORT_ja.md)
- [Lower row -1 mm / ROI50 calculation report](NGsolve_fast/runs/opt_outer2_lower1_depth62_z50_20261102_v2/output/REPORT_ja.md)
- [Lower row -1 mm / ROI40 calculation report](NGsolve_fast/runs/opt_outer2_lower1_depth62_z40_20261102_v1/output/pdf/magnet_optimization_ROI40_report.pdf)
- [ROI40 illustrated PDF](NGsolve_fast/runs/opt_outer2_lower1_depth62_z40_20261102_v1/output/pdf/magnet_optimization_ROI40_report.pdf)
- [ROI50 center-axis plot](NGsolve_fast/artifacts/axis_z50_20261102_v1/center_axis_field_gradient.png)
- [ROI40 center-axis plot](NGsolve_fast/artifacts/axis_z40_20261102_v1/center_axis_field_gradient.png)

## Adopted status, not optimality certificates

ROI32: 30 iterations, iteration limit. ROI50: original v1 stopped at the CAD angle limit after 3 iterations; validated inward remeshed finite differences completed the missing sensitivity, and v2 continued for 27 iterations (30 total), ending at the iteration limit. ROI40: boundary sensitivity h/h2 mismatch 5.633% exceeded the unchanged 3% guard at iteration28; converged feasible evaluation153 was independently validated and adopted. No precision or physical constraints were relaxed. Existing prior slit ROI36 was already archived at e330e935; the catalog reuses its light evidence and figures for comparison, without duplicating its full run.

All three new adopted fields passed saved cold/p5/outer-boundary/ROI checks and geometric/contact checks. These are existing numerical validation results, not freshly rerun solves. New archive checks cover static angle reduction/geometry/ROI invariants, syntax, evidence consistency, content/size/privacy and exact staged bytes. The previous matrix-symmetry issue and ROI40 boundary-gradient stability issue remain unresolved; no certified optimum is claimed.

## Retention and reproducibility

Full meshes, potentials, large worker arrays, compiled binaries and repeated intermediate files remain in C:/dev/NGsolve_fast. SHA256, size and relative source location are indexed under repository catalog/session_20261102_segmented_outer20/source_inventory_*.json. Git is not a complete backup of raw data. General file cap is 2 MiB; explicitly requested final PDFs and compact catalog/axis plot NPZs are retained up to 10 MiB so the documents and figures remain reproducible. Restore omitted originals by their hashes before rerunning field extraction; plot-only regeneration uses the retained catalog arrays.

The original source manifests and reports are frozen provenance and can reference omitted local material. The archive preparation/payload index is authoritative for this Git snapshot. Original numerical source bytes are preserved; any Library identifier redactions in archival copies are listed in preparation.json. Credentials, Library transfer helpers/identities/receipts and upload bookkeeping are excluded. No new optimization, full-field solve, Space write, repository visibility change or unrelated disk/Fusion study is part of this commit.
'''
 (STAGE/SNAP.parent/'README.md').write_text(readme,encoding='utf8')
 verify(STAGE);print(json.dumps(report),flush=True)
def refresh_links():
 """Repair only archive-copy links; preserve original reports and scientific data."""
 repo=Path('C:/dev/ngsolve-magnet-design');catalog=STAGE/SNAP/'catalog/outer20_segmented_20261102_v1';changes=[]
 names={'A':'opt_outer3_slit_depth62_z36_20261101_v1','B':RUNS[0],'C':RUNS[2]}
 for label,name in names.items():
  f=catalog/'sources'/label/'output/REPORT_ja.md';old=f.read_text(encoding='utf8')
  canonical=(Path('projects/magnet_3d/snapshots/session_20261101_outer3_depth62/NGsolve_fast') if label=='A' else SNAP)/'runs'/name/'output'
  def replace(m):
   link=m.group(2)
   if link.startswith(('https:','http:','#','mailto:')):return m.group(0)
   target=Path(os.path.normpath(str(canonical/link)))
   assert (STAGE/target).is_file() or (repo/target).is_file(),str(target)
   rel=os.path.relpath(target,f.relative_to(STAGE).parent).replace('\\','/')
   return m.group(1)+rel+m.group(3)
  new=re.sub(r'(!?\[[^\]]*\]\()([^)]+)(\))',replace,old)
  if new!=old:f.write_text(new,encoding='utf8');changes.append({'path':f.relative_to(STAGE).as_posix(),'reason':'Rebase report-copy relative links to canonical current/prior frozen snapshot; original report untouched'})
 rootreadme=STAGE/SNAP.parent/'README.md';s=rootreadme.read_text(encoding='utf8');s=s.replace('NGsolve_fast/runs/opt_outer2_lower1_depth62_z40_20261102_v1/output/REPORT_ja.md','NGsolve_fast/runs/opt_outer2_lower1_depth62_z40_20261102_v1/output/pdf/magnet_optimization_ROI40_report.pdf');rootreadme.write_text(s,encoding='utf8')
 # Retain the exact current archive utility, including this explicit repair route.
 own=Path(__file__).resolve();copy=STAGE/SNAP/own.relative_to(P);shutil.copyfile(own,copy)
 changes.append({'path':copy.relative_to(STAGE).as_posix(),'reason':'Current archive utility with explicit report-link repair mode'})
 changed={q['path'] for q in changes};payload=[]
 for f in sorted((STAGE/CAT).glob('payload_files_*.json')):
  rows=read(f)
  for r in rows:
   if r['path'] in changed:
    target=STAGE/r['path'];r['bytes']=target.stat().st_size;r['sha256']=sha(target)
    if target==copy:r['original_sha256']=sha(own)
  write(f,rows);payload+=rows
 for f in sorted((STAGE/CAT).glob('source_inventory_*.json')):
  rows=read(f)
  for r in rows:
   if (SNAP/r['source_relative_path']).as_posix() in changed:
    if r['source_relative_path']==own.relative_to(P).as_posix():r.update(bytes=own.stat().st_size,sha256=sha(own))
    else:r['disposition']+='; archive-copy relative report links rebased'
  write(f,rows)
 prep=read(STAGE/CAT/'preparation.json');prep['archival_link_adjustments']=changes;prep['payload_bytes']=sum(r['bytes'] for r in payload);write(STAGE/CAT/'preparation.json',prep)
 verify(STAGE);print(json.dumps({'archive_link_repairs':len(changes)-1,'original_reports_modified':False}))
def install(repo):
 repo=repo.resolve();assert repo==Path('C:/dev/ngsolve-magnet-design').resolve();verify(STAGE)
 for r in (CAT,SNAP.parent):assert not (repo/r).exists(),'No overwrite allowed'
 for r in (CAT,SNAP.parent):shutil.copytree(STAGE/r,repo/r)
 verify(repo)
ap=argparse.ArgumentParser();group=ap.add_mutually_exclusive_group(required=True);group.add_argument('--prepare',action='store_true');group.add_argument('--verify-root',type=Path);group.add_argument('--install',type=Path);group.add_argument('--refresh-links',action='store_true');a=ap.parse_args()
if a.prepare:prepare()
elif a.verify_root:verify(a.verify_root)
elif a.refresh_links:refresh_links()
else:install(a.install)
