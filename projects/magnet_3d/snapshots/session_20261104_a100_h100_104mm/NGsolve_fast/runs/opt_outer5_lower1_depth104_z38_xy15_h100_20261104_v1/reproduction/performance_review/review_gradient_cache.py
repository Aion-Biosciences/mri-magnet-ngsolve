"""Isolated cache-control regression; synthetic data only, no FEM or network."""
import ast, difflib, hashlib, json
from pathlib import Path
from datetime import datetime, timezone
import numpy as np

P=next(q for q in Path(__file__).resolve().parents if (q/'AGENTS.md').is_file() and (q/'tools/manage.py').is_file())
A=P/'artifacts/lambda104_z38_xy15_h100_20261104'
source=P/'runs/opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v1/code/gpu_search.py'
original=source.read_text(encoding='utf8')
original_hash=hashlib.sha256(source.read_bytes()).hexdigest()
replacements={
 "for key,metric,unit in [('J','J',1.),('mean_T','mean_mT',.001)]:":"for metric_key,metric,unit in [('J','J',1.),('mean_T','mean_mT',.001)]:",
 "derivatives[key]=dict(coarse=coarse,fine=fine,relative_step_difference=error)":"derivatives[metric_key]=dict(coarse=coarse,fine=fine,relative_step_difference=error)",
 "r['gradients_per_radian'][key][j]=float(fine)":"r['gradients_per_radian'][metric_key][j]=float(fine)",
}
corrected=original
for before,after in replacements.items():
 assert corrected.count(before)==1,before
 corrected=corrected.replace(before,after)
out=A/('safe_acceleration_review_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f'))
out.mkdir(exist_ok=False)
(out/'gpu_search_proposed.py').write_text(corrected,encoding='utf8')
(out/'gradient_cache_key.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),corrected.splitlines(True),fromfile='gpu_search.py',tofile='gpu_search.py')),encoding='utf8')

def utc():return datetime.now(timezone.utc).isoformat()
def save(path,value):path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf8')
def exercise(text,name):
 root=out/name;root.mkdir();(root/'results').mkdir()
 folder=root/'synthetic_no_FEM';folder.mkdir()
 x=np.full(30,.1)
 r=dict(complete=False,boundary_fd_columns=[28,29],backend='gpu',setup={'backend':'gpu-assembly'},angles_rad=x.tolist(),gradients_per_radian={'J':(np.arange(1,31)*1e-4).tolist(),'mean_T':np.full(30,.001).tolist()})
 save(folder/'gradient.json',r)
 methods=[n for n in ast.walk(ast.parse(text)) if isinstance(n,ast.FunctionDef) and n.name=='gradient']
 assert len(methods)==1
 scope=dict(np=np,json=json,Path=Path,R=root,save=save,utc=utc,valid=lambda *_:True,selected_setup=lambda *_:'gpu-assembly')
 exec(compile(ast.Module(body=[methods[0]],type_ignores=[]),str(source),'exec'),scope)
 class SyntheticSearch:
  def __init__(self):self.derivatives={};self.calls=0;self.lookups=[];self.spec={'FD_step_deg':.25};self.template={}
  def key(self,point):return hashlib.sha256(np.asarray(point,dtype=float).tobytes()).hexdigest()
  def evaluate(self,point,label):
   self.lookups.append(label)
   value=float(1+np.dot(np.arange(1,31)*1e-4,point))
   return dict(J=value,objective_score_ppm=value**.5*1e6,mean_mT=float(40+np.sum(point)),source_folder=str(folder))
  def emit(self,*args,**kwargs):pass
  def launch(self,*args,**kwargs):raise AssertionError('No worker should launch in a synthetic cache-control test')
 SyntheticSearch.gradient=scope['gradient']
 s=SyntheticSearch();a=s.gradient(x);first=(s.calls,len(s.lookups));b=s.gradient(x);second=(s.calls,len(s.lookups))
 assert all(np.array_equal(u,v) for u,v in zip(a,b))
 assert json.loads((folder/'gradient.json').read_text())['complete']
 return dict(first_gradient_calls=first[0],after_repeat_gradient_calls=second[0],first_lookup_count=first[1],after_repeat_lookup_count=second[1],reused_on_repeat=first==second,cache_has_angle_key=s.key(x) in s.derivatives,cache_has_metric_key='mean_T' in s.derivatives,synthetic_boundary_lookups=sum('boundary_fd' in v for v in s.lookups),gradient_values=[v.tolist() for v in a],actual_FEM_solves=0)

old=exercise(original,'original');new=exercise(corrected,'proposed')
assert not old['reused_on_repeat'] and old['cache_has_metric_key']
assert new['reused_on_repeat'] and new['cache_has_angle_key'] and not new['cache_has_metric_key']
assert old['synthetic_boundary_lookups']==new['synthetic_boundary_lookups']==6
assert np.array_equal(old['gradient_values'],new['gradient_values'])
assert hashlib.sha256(source.read_bytes()).hexdigest()==original_hash
report=dict(passed=True,utc=utc(),scope='Synthetic cache-control regression only; not a field, geometry or physical sensitivity validation.',source_sha256=original_hash,active_run_source_changed=False,remote_changes=False,actual_FEM_solves=0,original=old,proposed=new,finding='Inner metric loop shadows the angle-cache key after partial CAD-boundary gradients. A repeated request does one extra cached center lookup and metadata write; saved gradients prevent duplicate field/adjoint solves.',proposed_patch_applied=False,expected_performance_scope='Small Python/metadata overhead only. Does not remove the required six independently remeshed finite-difference fields. No material speedup claimed.')
save(out/'review.json',report)
print(json.dumps({k:v for k,v in report.items() if k not in ['original','proposed']}))
