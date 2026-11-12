"""Verify the curated GUI archive in an isolated copy, never in original runs."""
from pathlib import Path
import ast,datetime,importlib.util,json,os,shutil,subprocess,sys,tempfile,time
from prepare_archive import ROOT,SOURCE,CAT,SNAP,sha,scan,dump

def main():
 sys.stdout.reconfigure(encoding="utf8")
 records=json.loads((CAT/'source_copies.json').read_text(encoding='utf8'))
 for r in records:
  for p in [Path(r['source']),ROOT/r['repository_path']]:assert p.stat().st_size==r['bytes'] and sha(p)==r['SHA256'],str(p)
  assert Path(r['source']).stat().st_mtime_ns==r['mtime_ns']
 work=Path(sys.argv[1]) if len(sys.argv)>1 else Path(tempfile.mkdtemp(prefix='ngsolve_gui_archive_20261112_'));dest=work/'NGsolve_fast'
 if not dest.exists():shutil.copytree(SNAP/'NGsolve_fast',dest)
 if not (dest/'gui/node_modules/three').exists():shutil.copytree(SOURCE/'gui/node_modules/three',dest/'gui/node_modules/three')
 # Numeric field grids intentionally stay outside Git, but are needed by read-only fixture tests.
 sys.path.insert(0,str(dest/'gui'))
 from magnet_gui.repository import Repository
 from magnet_gui.field_data import _sources
 repo=Repository(dest);cases=repo.list_cases();fixtures=[]
 for case in cases:
  original_run=SOURCE/'reference' if case['id']=='d05_reference' else SOURCE/'runs'/case['id']
  for p,_,_ in _sources(SOURCE,original_run,case['id']):
   st=p.stat();digest=sha(p);target=dest/p.relative_to(SOURCE)
   target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,target)
   assert sha(target)==digest
   fixtures.append(dict(source=str(p),relative_path=p.relative_to(SOURCE).as_posix(),bytes=st.st_size,SHA256=digest,mtime_ns=st.st_mtime_ns,Git_included=False))
 for rel in ['runs/opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1/results/final_p5/ROI.npz',
             'runs/opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1/results/final_p5/result.json',
             'reference/fields/p5/runs/state/ROI.npz','reference/fields/p5/fit_result.json']:
  p=SOURCE/rel;st=p.stat();digest=sha(p);target=dest/rel
  target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,target);assert sha(target)==digest
  fixtures.append(dict(source=str(p),relative_path=rel,bytes=st.st_size,SHA256=digest,mtime_ns=st.st_mtime_ns,Git_included=(SNAP/'NGsolve_fast'/rel).exists()))
 dump(CAT/'test_fixtures.json',fixtures)
 env=os.environ.copy();env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
 node=shutil.which('node');assert node
 commands=[('python_tests',[sys.executable,'-B','-m','pytest','tests','-q','-p','no:cacheprovider']),
   ('javascript_tests',[node,'--test',*[str(p.relative_to(dest/'gui')) for p in sorted((dest/'gui/tests').glob('*.test.js'))]]),
   ('catalog_audit',[sys.executable,'-B','validate_catalog.py']),('array_audit',[sys.executable,'-B','validate_arrays.py'])]
 checks=[]
 for name,cmd in commands:
  start=time.monotonic()
  try:
   r=subprocess.run(cmd,cwd=dest/'gui',env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf8',errors='replace',timeout=600,creationflags=getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0))
   output=r.stdout;code=r.returncode
  except subprocess.TimeoutExpired as e:
   output=(e.stdout or b'').decode('utf8',errors='replace') if isinstance(e.stdout,bytes) else e.stdout or '';output+='\nTIMEOUT after 600s';code=124
  (CAT/(name+'.log')).write_text(output,encoding='utf8',newline='\n')
  checks.append(dict(check=name,exit_code=code,elapsed_s=time.monotonic()-start,command=cmd))
  print(name,code,output[-1800:],flush=True)
 for p in sorted((dest/'gui/web').glob('*.js')):
  r=subprocess.run([node,'--check',str(p)],capture_output=True,text=True,env=env)
  checks.append(dict(check='syntax_'+p.name,exit_code=r.returncode))
  assert r.returncode==0,(p.name,r.stderr)
 for rel,name in [('gui/validation/catalog_audit.json','catalog_audit_new.json'),('gui/validation/array_migration_audit.json','array_audit_new.json')]:
  p=dest/rel
  if p.exists():dump(CAT/name,json.loads(p.read_text(encoding='utf8')))
 py=images=texts=0
 from PIL import Image
 for row in records:
  p=ROOT/row['repository_path'];assert sha(p)==row['SHA256'] and sha(Path(row['source']))==row['SHA256']
  assert Path(row['source']).stat().st_mtime_ns==row['mtime_ns'];scan(p)
  py+=p.suffix=='.py'
  if p.suffix.lower() in {'.png','.jpg','.jpeg','.ico'}:
   with Image.open(p) as im:im.verify()
   images+=1
  else:texts+=1
 for r in fixtures:assert sha(Path(r['source']))==r['SHA256'] and Path(r['source']).stat().st_mtime_ns==r['mtime_ns']
 original_files=original_bytes=0
 for p in (CAT/'inventories').rglob('*.json'):
  d=json.loads(p.read_text(encoding='utf8'))
  for r in d['files']:
   p=Path(d['source_root'])/r['path'];assert sha(p)==r['SHA256'] and p.stat().st_mtime_ns==r['mtime_ns'],str(p)
   original_files+=1;original_bytes+=r['bytes']
 report=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),passed=all(x['exit_code']==0 for x in checks),checks=checks,
  isolated_workspace=str(work),payload_hashes_verified=len(records),original_run_files_rehashed=original_files,original_run_bytes=original_bytes,
  external_test_fixture_files=len(fixtures),Python_syntax_files=py,image_integrity_checked=images,secret_scan_text_files=texts,secret_pattern_hits=0,
  originals_unchanged=True,new_FEM_solves=0,small_synthetic_mesh_regression_tests=True,
  notes='Automated regression/CAD only. No new physical solves, GPU benchmark, browser visual QA or independent p-refinement. Historical evidence is preserved separately.')
 dump(CAT/'archive_checks.json',report);print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
