"""Read-only archive checks; no solvers, network, or writes in frozen snapshots."""
from pathlib import Path
import ast, datetime, importlib.util, json, math, re, sys
import numpy as np
import pymupdf
from prepare_archive import ROOT, CAT, SNAP, RUN_IDS, read, sha, check_content

def equivalent(a,b,path='root'):
 assert type(a)==type(b) or isinstance(a,(int,float)) and isinstance(b,(int,float)),path
 if isinstance(a,dict):
  assert a.keys()==b.keys(),(path,set(a)^set(b))
  for k in a: equivalent(a[k],b[k],path+'.'+k)
 elif isinstance(a,list):
  assert len(a)==len(b),path
  for i,(x,y) in enumerate(zip(a,b)): equivalent(x,y,path+f'[{i}]')
 elif isinstance(a,float): assert math.isclose(a,b,rel_tol=2e-13,abs_tol=5e-13),(path,a,b)
 else: assert a==b,(path,a,b)

def model_checks(run,summary):
 n=summary['variable_count'];model_path=run/'code'/f'model{n}.py'
 spec=importlib.util.spec_from_file_location('archive_model_'+run.name,model_path)
 model=importlib.util.module_from_spec(spec);spec.loader.exec_module(model)
 best=read(run/'best_feasible.json');saved=read(run/'results'/best['label']/'case3d.json')
 rebuilt=model.build(np.array(best['q']));equivalent(rebuilt,saved)
 equivalent(model.build(),read(run/'config/case3d.json'))
 assert len(rebuilt['magnets'])==summary['physical_magnet_count']
 assert rebuilt['outer_variable_indices']==[] and not rebuilt['strength_variables']
 assert all(m['strength']==1. for m in rebuilt['magnets'].values())
 assert rebuilt['ROI']==summary['ROI']
 q=np.linspace(-1.1,1.1,n);h=1e-6;cfg=model.build(q);magnetic=[];shape=[];counts=[]
 for j in range(n):
  qp=q.copy();qm=q.copy();qp[j]+=h;qm[j]-=h
  cp,cm=model.build(qp),model.build(qm);deriv=model.br_derivative(cfg,j)
  errors=[]
  for name in cfg['magnets']:
   fd=(np.array(cp['magnets'][name]['Br_xyz_T'])-cm['magnets'][name]['Br_xyz_T'])/(2*h)
   errors.append(float(np.max(abs(fd-np.array(deriv.get(name,[0,0,0]))))))
  magnetic.append(max(errors));assert max(errors)<1e-8
  plus={d['name']:d for d in cp['layout']['solids']};minus={d['name']:d for d in cm['layout']['solids']}
  errors=[];affected=0
  for d in cfg['layout']['solids']:
   if not d['name'].startswith('inner'):continue
   offset=np.array(d['vertices_mm'])-np.array(d['center_xz_mm'])
   expected=d['rotation_sign']*np.c_[-offset[:,1],offset[:,0]] if d['angle_variable']==j else np.zeros_like(offset)
   fd=(np.array(plus[d['name']]['vertices_mm'])-minus[d['name']]['vertices_mm'])/(2*h)
   errors.append(float(np.max(abs(fd-expected))));affected+=int(d['angle_variable']==j)
  assert max(errors)<1e-7
  assert affected==((2 if j%3==0 else 4) if j<18 or n==24 else 4)
  for name in ['steel','outer_L','outer_R']:assert plus[name]==minus[name]
  shape.append(max(errors));counts.append(affected)
 return dict(variables=n,magnets=len(rebuilt['magnets']),reconstructed_saved_config=True,
   maximum_Br_FD_error_T_per_rad=max(magnetic),maximum_shape_FD_error_mm_per_rad=max(shape),
   affected_magnet_counts=counts,fixed_outer_yoke_verified=True)

def main(originals=False):
 copies=read(CAT/'source_copies.json')
 for row in copies:
  p=ROOT/row['repository_path'];assert p.stat().st_size==row['bytes'] and sha(p)==row['SHA256'],row['repository_path']
 syntax=0;json_files=0;text_scan=0;pdfs=[];pngs=0
 for p in sorted(list(SNAP.rglob('*'))+list(CAT.rglob('*'))):
  if not p.is_file() or p.name=='archive_checks.json':continue
  assert p.suffix not in ['.pem','.key','.so','.pyc','.vol','.sol','.npz','.npy','.brep','.gz','.zip']
  assert p.stat().st_size <= (10 if p.suffix.lower() in ['.pdf','.png'] else 2)*1024**2,p
  check_content(p);text_scan+=int(p.suffix.lower()!='.png')
  if p.suffix=='.py':ast.parse(p.read_text(encoding='utf-8-sig'),filename=str(p));syntax+=1
  if p.suffix=='.json':read(p);json_files+=1
  if p.suffix=='.pdf':
   with pymupdf.open(p) as d:
    assert len(d)>0 and all(page.get_text().strip() for page in d)
    pdfs.append(dict(path=p.relative_to(ROOT).as_posix(),pages=len(d)))
  if p.suffix=='.png':
   from PIL import Image
   with Image.open(p) as im:im.verify()
   pngs+=1
 results=[]
 for rid in RUN_IDS:
  run=SNAP/'NGsolve_fast/runs'/rid
  if not rid.startswith('opt_'):continue
  d=read(run/'output/FINAL_SUMMARY.json');best=read(run/'best_feasible.json');completion=read(run/'completion.json')
  assert completion['completed'] and completion['selected']==d['selected']==best['label'] and best['feasible']
  opt=read(run/'optimization_summary.json')
  assert opt['iterations']==30 and not opt['success'] and opt['stop_reason']=='iteration_limit'
  assert d['numerical_validation_complete'] and not d['visual_QA_pending']
  assert read(run/'output/visual_QA.json')['passed']
  assert all(v['passed'] for v in d['validation'].values())
  assert all(v>=0 for v in d['constraint_margins'].values())
  residuals={}
  for folder in (run/'results').iterdir():
   result=read(folder/'result.json');cfg=read(folder/'case3d.json')
   assert result['complete'] and result['nonlinear_relative_residual']<1e-12
   assert cfg['design_variables']==best['q']
   m=result['metrics'];j=m['residual_variance_normalized']+4.562227340614752e-5*m['gradient_norm_T_m']**2
   assert abs(j-m['J'])<1e-16 and m['mean_mT']>=28
   residuals[folder.name]=result['nonlinear_relative_residual']
  item=model_checks(run,d)
  item.update(run=rid,selected=d['selected'],saved_validation=list(d['validation']),saved_field_residuals=residuals,
   optimization_converged=False,stop_reason='iteration_limit',omitted_new_checks=d.get('omitted_new_checks',[]))
  if 'roi40' in rid:
   assert d['omitted_new_checks']==['separate cold-p4','outer-domain enlargement','nonlinear Taylor']
   assert set(d['validation'])=={'p5','ROI_quadrature'}
  results.append(item)
 links=re.findall(r'\]\(([^)]+)\)',(SNAP/'README.md').read_text(encoding='utf8'))
 assert all((SNAP/link).is_file() for link in links)
 original_count=0;original_bytes=0
 if originals:
  for manifest in (CAT/'inventories').rglob('*.json'):
   d=read(manifest);base=Path(d['source_root'])
   for row in d['files']:
    p=base/row['path'];assert p.stat().st_size==row['bytes'] and sha(p)==row['SHA256'],str(p)
    original_count+=1;original_bytes+=row['bytes']
 result=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),passed=True,new_FEM_solves=0,
   scope='New copy, syntax, model-map and archive checks only. Saved numerical/visual checks were not rerun.',
   payload_hashes_verified=len(copies),Python_syntax_files=syntax,JSON_files=json_files,secret_scan_text_files=text_scan,
   secret_pattern_hits=0,PNG_integrity_checked=pngs,PDF_structure_checked=pdfs,README_links=len(links),
   originals_rehashed=original_count,original_bytes_rehashed=original_bytes,models=results)
 print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main('--originals' in sys.argv)
