"""Curate completed November 7-8 runs. Reads originals; never launches FEM or Git.

Only run against a new snapshot destination. Keep originals and frozen snapshots unchanged.
"""
from pathlib import Path
import ast, datetime, hashlib, json, re, shutil

SESSION = 'session_20261108_yoke11p5_magnet98'
ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path('C:/dev/NGsolve_fast')
CAT = ROOT/'catalog'/SESSION
SNAP = ROOT/'projects/magnet_3d/snapshots'/SESSION
RUN_IDS = [
 'proposal_yoke11p5_outer16_innerup0p5_depth70_roi36_20261107_v1',
 'opt_yoke11p5_outer16_innerup0p5_depth70_roi36_cpu4_20261107_v1',
 'proposal_3mm6seg_raise_addlower_depth70_roi36_20261107_v1',
 'opt_3mm6seg_raise_addlower_depth70_roi36_gpu_20261107_v1',
 'opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1',
]
EXCLUDE_NAMES = {'library_identity.json','delivery.json','CONTINUE.txt','ssh_public_parameters.json',
 'host_key_candidate.pub','host_key_confirmed.pub','host_identity_observed.json','remote_inventory.json',
 'recovery_resume_record.json','transfer_verified.json'}
PATTERNS = {
 'private_key': r'-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----',
 'credential_token': r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{40,}|\bsk-(?:proj-)?[A-Za-z0-9_-]{30,}|\bxox[baprs]-[A-Za-z0-9-]{20,}',
 'URL_credentials': r'https?://[^\s/@:]+:[^\s/@]+@',
 'signed_transfer': r'(?i)[?&](?:X-Amz-Signature|X-Goog-Signature|sig)=[a-zA-Z0-9%+/]{8,}',
 'Library_identity': r'libfile_[a-zA-Z0-9]{8,}|file-service://[a-zA-Z0-9]',
 'literal_credential': r'''(?i)(?:api[_-]?key|access[_-]?token|auth[_-]?token|password|client[_-]?secret|aws_secret_access_key)\s*[:=]\s*["'][^"'\s]{12,}["']''',
}
def read(p): return json.loads(p.read_text(encoding='utf8'))
def sha(p):
 with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def dump(p,obj):
 p.parent.mkdir(parents=True,exist_ok=True)
 p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
def check_content(p):
 if p.suffix.lower()=='.png': return
 if p.suffix.lower()=='.pdf':
  import pymupdf
  with pymupdf.open(p) as d: text='\n'.join(page.get_text() for page in d)
 else: text=p.read_text(encoding='utf-8-sig')
 hits=[name for name,pattern in PATTERNS.items() if re.search(pattern,text)]
 assert not hits,(str(p),hits)
def closure(run):
 c=run/'code'
 if run.name.startswith('proposal_'):
  todo=['build_proposal.py','plot_proposal.py','validate_geometry_proposal.py','propose_geometry.py']
 else:
  n='27' if '3mm6seg' in run.name else '24'
  todo=[f'{stem}{n}.py' for stem in ['prepare','pipeline','check_kinematics','validate','certify','model','motion','plot','report','finalize']]
  todo+=['check_shared_kinematics.py','postprocess24.py','audit_artifacts24.py','report_pdf24.py','pdf_layout24.py'] if n=='24' else []
  todo+=['monitor_gpu.py','cache_bddc_build.py','cache_bddc_stable_source.cpp','gpu_assembly_build.py','gpu_coarse_build.py','gpu_resident_csr_build.py','cudss_LICENSE.txt']
 seen=set()
 while todo:
  name=todo.pop()
  if name in seen or not (c/name).is_file(): continue
  seen.add(name)
  if Path(name).suffix!='.py': continue
  for node in ast.walk(ast.parse((c/name).read_text(encoding='utf8'))):
   names=[]
   if isinstance(node,ast.Import): names=[v.name.split('.')[0]+'.py' for v in node.names]
   elif isinstance(node,ast.ImportFrom) and node.module: names=[node.module.split('.')[0]+'.py']
   elif isinstance(node,ast.Constant) and isinstance(node.value,str):
    names=re.findall(r'\b[A-Za-z_][A-Za-z0-9_]*\.(?:py|cpp)\b',node.value)
    if (c/(node.value+'.py')).is_file(): names.append(node.value+'.py')
   todo.extend(n for n in names if (c/n).is_file())
 return sorted(seen)
def select(run):
 selected={'code/'+n for n in closure(run)}
 names=['ACTIVE_WORKFLOW.txt','linux_python.sh','remote_python.sh','prepared.json','REPRODUCE.txt','prepare_roi40.py',
        'best_feasible.json','initial_evaluation.json','optimization_summary.json','pipeline_summary.json','postprocess_status.json','completion.json']
 selected.update(n for n in names if (run/n).is_file())
 for sub in ['config','source','validation','inputs_2d','logs','output','environment','diagnostics']:
  for p in (run/sub).rglob('*'):
   if not p.is_file() or any(a in p.parts for a in ['__pycache__','rendered','phase_markers']): continue
   if p.name in EXCLUDE_NAMES or p.suffix.lower() not in ['.json','.jsonl','.csv','.txt','.log','.png','.pdf','.svg','.py']: continue
   rel=p.relative_to(run).as_posix()
   if sub=='config' and p.name in ['case.json','geometry_template.json']: continue
   if sub=='source' and p.suffix not in ['.json']: continue
   if sub=='environment' and p.name!='requirements-gpu-linux.txt': continue
   if sub=='logs' and p.name in ['remote_progress.jsonl','pipeline_launcher.log','telemetry_launcher.log']: continue
   if sub=='output' and p.name=='conditions.txt': continue  # Duplicate proposal text; summary records conditions.
   selected.add(rel)
 if (run/'best_feasible.json').exists():
  best=read(run/'best_feasible.json')['label']
  for d in [best,'final_cold','final_p5','final_outer']:
   for name in ['case3d.json','result.json','geometry_checks.json','Newton_history.json','total_gradients.json']:
    rel='results/'+d+'/'+name
    if (run/rel).is_file(): selected.add(rel)
 return sorted(selected)
def main():
 assert not SNAP.exists(),'Refuse to overwrite an existing/frozen snapshot'
 copies=[];summary=[]
 # Validate all selected bytes before creating any snapshot payload.
 plans={}
 for rid in RUN_IDS:
  run=SOURCE/'runs'/rid
  if rid.startswith('opt_'): assert read(run/'completion.json')['completed']
  assert not list(run.glob('*.lock'))
  plans[rid]=select(run)
  for rel in plans[rid]:
   p=run/rel
   assert p.stat().st_size <= (10 if p.suffix.lower() in ['.png','.pdf'] else 2)*1024**2,(str(p),p.stat().st_size)
   check_content(p)
 for rid in RUN_IDS:
  run=SOURCE/'runs'/rid; selected=set(plans[rid]);inv=[];run_copies=[]
  for p in sorted(run.rglob('*')):
   if not p.is_file(): continue
   assert not p.is_symlink() and p.resolve().is_relative_to(run.resolve())
   rel=p.relative_to(run).as_posix();st=p.stat();digest=sha(p)
   assert (st.st_size,st.st_mtime_ns)==(p.stat().st_size,p.stat().st_mtime_ns),str(p)
   archived=rel in selected
   inv.append(dict(path=rel,bytes=st.st_size,SHA256=digest,archived=archived))
   if archived:
    dst=SNAP/'NGsolve_fast/runs'/rid/rel
    dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
    assert sha(dst)==digest
    row=dict(source=str(p),repository_path=dst.relative_to(ROOT).as_posix(),bytes=st.st_size,SHA256=digest)
    copies.append(row);run_copies.append(row)
  assert len(run_copies)==len(selected)
  for i in range(0,len(inv),500):
   dump(CAT/'inventories'/rid/f'files_{i//500:03}.json',dict(source_root=str(run),files=inv[i:i+500]))
  row=dict(run=rid,source_files=len(inv),source_bytes=sum(r['bytes'] for r in inv),payload_files=len(run_copies),payload_bytes=sum(r['bytes'] for r in run_copies),code_modules=closure(run))
  if rid.startswith('opt_'):
   d=read(run/'output/FINAL_SUMMARY.json')
   row.update(selected=d['selected'],ROI=d['ROI'],magnets=d['physical_magnet_count'],variables=d['variable_count'],
              selected_p4=d['selected_p4'],independent_p5=d['independent_p5'],
              saved_validation={k:v.get('passed') for k,v in d['validation'].items()},
              omitted_new_checks=d.get('omitted_new_checks',[]),optimization_converged=False,stop_reason='iteration_limit')
  summary.append(row)
  print(json.dumps({k:v for k,v in row.items() if k in ['run','source_files','source_bytes','payload_files','payload_bytes']},ensure_ascii=False),flush=True)
 dump(CAT/'source_copies.json',copies)
 dump(CAT/'preparation.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),runs=summary,new_FEM_solves=0,
      source_bytes_preserved=True,scope='Five new runs after d9a341d0; proposals and completed optimizations, not older omitted exploratory runs.',
      excluded='Meshes, saved fields, NPZ/NPY, BREP, shared libraries, caches, phase markers, duplicate HTML/PDF renderings, archives, transfer/credential/Library records, live monitoring state, inactive inherited code/config and deployment orchestration.',
      validation_note='Saved numerical and visual QA records are preserved, not newly executed. ROI40 has reused validation and omitted cold-p4/outer-domain/nonlinear Taylor checks.'))
if __name__=='__main__': main()
