import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
import sys,json,time,argparse
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'));os.chdir(R)
ap=argparse.ArgumentParser();ap.add_argument('--mode');ap.add_argument('--threads',type=int);ap.parse_args()
import numpy as np
from homogeneity_engine import HomogeneityEngine
from native_backend import evaluation_threads
def save(data):
 p=R/'results/diagnostic.json';tmp=p.with_suffix('.pending');tmp.write_text(json.dumps(data,indent=2)+'\n');os.replace(tmp,p)
started=time.perf_counter();q=np.r_[np.ones(20),np.zeros(20)];out=dict(purpose='Strict residual recovery; no optimizer or tolerance change',phases=[])
with evaluation_threads(8,task_manager=True):
 e=HomogeneityEngine(initial_solution='');e.phase='residual_diagnostic_cold8';e.config['numerics']['max_iterations']=18
 try:r=e.state_solve(q,cold=True);err=None
 except RuntimeError as ex:r=None;err=str(ex)
 e.g.Save(str(R/'checkpoints/near_roundoff_8.sol'));e.initial_vector=e.g.vec.FV().NumPy().copy()
 out['phases'].append(dict(threads=8,result=r,error=err));save(out)
with evaluation_threads(1,task_manager=True):
 e.phase='residual_diagnostic_polish1';e.config['numerics']['max_iterations']=6
 try:r=e.state_solve(q,cold=False);err=None
 except RuntimeError as ex:r=None;err=str(ex)
 e.g.Save(str(R/'checkpoints/polished_1.sol'));out['phases'].append(dict(threads=1,result=r,error=err));save(out)
checks=[]
for T in [1,8]:
 with evaluation_threads(T,task_manager=True):
  e.form.Apply(e.zero,e.res);scale=np.linalg.norm(e.res.FV().NumPy()[e.free]);e.form.Apply(e.g.vec,e.res);rel=float(np.linalg.norm(e.res.FV().NumPy()[e.free])/scale)
  vals=e.locations.evaluate_prepared(e.b,e.prepared,e.mesh,e.revision)
  from objective import value_and_derivative
  _,metrics=value_and_derivative(vals,e.w);checks.append(dict(threads=T,residual=rel,**metrics))
out.update(checks=checks,strict_pass_both=all(v['residual']<2e-14 for v in checks),elapsed_s=time.perf_counter()-started,accepted_as_baseline=False);save(out);print(json.dumps(out,indent=2),flush=True)
