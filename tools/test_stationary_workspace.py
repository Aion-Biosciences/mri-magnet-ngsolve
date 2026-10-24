"""Exercise safe archive relocation and rejection paths without any FEM import."""
import argparse,ast,hashlib,importlib.util,json,tempfile
from pathlib import Path
from prepare_stationary_workspace import prepare,CATALOG,sha

def tests(repo,overlay,work):
 def read(rel):return (overlay/rel if overlay and (overlay/rel).is_file() else repo/rel)
 m=json.loads(read(CATALOG).read_text(encoding='utf-8'));reports=[];numeric=0
 for s in m['studies']:
  out=work/s['id'];r=prepare(repo,overlay,s['id'],out,work/'relocated-originals')
  assert r['numerical_runs']==0
  for e in m['source_inventory']:
   if e['study']==s['id'] and e['tracked'] and e['source_relative'].endswith('.py'):
    old=ast.parse(read(e['destination']).read_text(encoding='utf-8-sig'));new=ast.parse((out/e['source_relative']).read_text(encoding='utf-8-sig'))
    nums=lambda tree:[v.value for v in ast.walk(tree) if isinstance(v,ast.Constant) and isinstance(v.value,(int,float,complex))]
    assert nums(old)==nums(new),e['source_relative'];numeric+=1
  try:prepare(repo,overlay,s['id'],out)
  except ValueError:pass
  else:raise AssertionError('Existing output not refused')
  cfg=json.loads((out/'config/optimization.json').read_text(encoding='utf-8'))
  assert Path(cfg['mesh_file']).is_relative_to(out)
  if cfg.get('initial_solution'):assert Path(cfg['initial_solution']).is_relative_to(out)
  reports.append({'id':s['id'],'copied':r['copied'],'rewrites':len(r['path_rewrites'])})
 fresh=work/'fresh_latest';prepare(repo,overlay,'a80_out15_yoke12_sym30',fresh,fresh=True)
 cfg=json.loads((fresh/'config/optimization.json').read_text())
 assert cfg['initial_solution'] is None and not list((fresh/'results').iterdir())
 spec=importlib.util.spec_from_file_location('archive_fresh_geometry',fresh/'code/case_spec.py')
 mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 case=mod.read_case();plan=mod.layout(case)
 assert case['geometry_mm']['inner_count']==30
 assert abs(plan['minimum_inner_clearance_mm']-1.5)<1e-8
 # Synthetic raw-file restoration proves hash failure occurs before writes.
 fixture=work/'fixture';(fixture/Path(CATALOG).parent).mkdir(parents=True)
 backup=work/'fixture_backup';src=backup/'fixture_case/inputs/mesh.vol';src.parent.mkdir(parents=True);src.write_bytes(b'small nonnumerical restore fixture\n')
 mini={'source_roots':{'task3':str(backup)},'original_repository':str(fixture),
  'studies':[{'id':'fixture','source_folder':'fixture_case','source_root_default':str(backup/'fixture_case'),'snapshot':'archive/fixture'}],
  'source_inventory':[{'study':'fixture','tracked':False,'source_relative':'inputs/mesh.vol','restorable_data':True,'sha256':sha(src)}]}
 mf=fixture/CATALOG;mf.write_text(json.dumps(mini))
 good=work/'restored';prepare(fixture,None,'fixture',good,data='all');assert (good/'inputs/mesh.vol').read_bytes()==src.read_bytes()
 src.write_bytes(b'wrong source')
 for bad in [work/'bad_hash',work/'Snapshots/new']:
  try:prepare(fixture,None,'fixture',bad,data='all')
  except ValueError:pass
  else:raise AssertionError('Unsafe restore accepted')
  assert not bad.exists()
 mini['source_inventory'][0]['source_relative']='../../escape.vol';mf.write_text(json.dumps(mini))
 bad=work/'traversal'
 try:prepare(fixture,None,'fixture',bad,data='all')
 except ValueError:pass
 else:raise AssertionError('Path traversal accepted')
 assert not bad.exists()
 return dict(passed=True,studies=reports,python_numeric_constants_unchanged=numeric,
  latest_fresh_empty_results=True,latest_cold_initialization=True,latest_geometry_minimum_gap_mm=plan['minimum_inner_clearance_mm'],
  rejection_checks=['existing output','frozen output','wrong raw hash before write','path traversal'],
  raw_fixture_restored=True,numerical_runs=0,NGSolve_imported=False)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument('--overlay',type=Path);p.add_argument('--work-parent',type=Path)
 a=p.parse_args();work=Path(tempfile.mkdtemp(prefix='stationary_archive_test_',dir=a.work_parent)).resolve()
 r=tests(a.repo,a.overlay,work);r['test_workspace']=str(work);(work/'test_result.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(r,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
