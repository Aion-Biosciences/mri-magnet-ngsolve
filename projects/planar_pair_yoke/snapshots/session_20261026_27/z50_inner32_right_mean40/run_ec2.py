import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import sys,argparse,json,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'code'))
def write(path,d):
 p=ROOT/path;t=p.with_suffix('.pending');t.write_text(json.dumps(d,indent=2,allow_nan=False)+'\n');os.replace(t,p)
def main():
 a=argparse.ArgumentParser();a.add_argument('--mode',choices=['mesh','check-start','optimize','validate'],required=True);a.add_argument('--threads',type=int,default=8);a.add_argument('--case');a=a.parse_args()
 os.chdir(ROOT);lock=ROOT/'RUNNING.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,str(os.getpid()).encode());os.close(fd)
 try:
  import numpy as np
  from native_backend import evaluation_threads
  from homogeneity_engine import HomogeneityEngine
  from constraint_tools import source,polar,chain
  from roundoff_gate import accepted
  cfg=json.loads((ROOT/'config/optimization.json').read_text());cfg['threads']=a.threads;write('config/optimization.json',cfg)
  assert cfg['mean_field_lower_bound_T']==.040
  with evaluation_threads(a.threads,task_manager=True):
   if a.mode=='mesh':
    from mesh_variant import main as mesh_main;mesh_main(a.case)
   elif a.mode=='check-start':
    assert not(ROOT/'results/initial_metrics.json').exists();t=time.perf_counter();q=np.asarray(cfg['initial_parameters']);assert np.array_equal(q,np.r_[np.ones(16),np.zeros(16)])
    e=HomogeneityEngine(initial_solution='');e.phase='mean40_fresh_allright_baseline';J,g,r=e.evaluate_uniformity(q,gradient=True,cold=True);gm=np.asarray(r['sensitivity']['mean_source_gradient'])
    assert r['strength_constraints_passed'] and r['mean_B_T']>0 and r['ROI']['center_mm']==[0.,50.]
    st=r['state_solve'];assert st['final_relative_residual']<2e-14 or st.get('roundoff_limited_accepted',False) and accepted(st['roundoff_evidence'])
    e.g.Save(str(ROOT/'results/initial_savedmesh.sol'));e.g.Save(str(ROOT/'inputs/resume.sol'));write('results/initial_metrics.json',r)
    cfg.update(initial_solution='inputs/resume.sol',objective_scale=1/J);write('config/optimization.json',cfg)
    print(json.dumps(dict(stage='baseline_cold_verified',CV_ppm=r['RMS_ppm'],weighted_RMS_ppm=r['weighted_RMS_ppm'],residual_RMS_ppm=r['residual_RMS_ppm'],slope_RMS_ppm=r['slope_RMS_ppm'],mean_mT=r['mean_B_T']*1000,mean_margin_mT=(r['mean_B_T']-.040)*1000,cold_with_gradient_s=time.perf_counter()-t)),flush=True)
    p=polar(q);d=np.random.default_rng(261040).normal(size=32);d/=np.linalg.norm(d);anJ=float(chain(p,g)@d);anM=float(chain(p,gm)@d);checks=[]
    for h in [1e-3,5e-4]:
     jp,_,rp=e.evaluate_uniformity(source(p+h*d),gradient=False);jm,_,rm=e.evaluate_uniformity(source(p-h*d),gradient=False)
     fdJ=(jp-jm)/(2*h);fdM=(rp['mean_B_T']-rm['mean_B_T'])/(2*h)
     checks.append(dict(h=h,objective_analytic=anJ,objective_central=fdJ,objective_relative_error=abs(fdJ-anJ)/max(abs(fdJ),abs(anJ),1e-15),mean_analytic_T=anM,mean_central_T=fdM,mean_relative_error=abs(fdM-anM)/max(abs(fdM),abs(anM),1e-15),plus_mean_T=rp['mean_B_T'],minus_mean_T=rm['mean_B_T']))
    passed=all(c['objective_relative_error']<5e-5 and c['mean_relative_error']<5e-6 for c in checks)
    result=dict(passed=passed,initial='All32 physical+x strength1',mean_floor_T=.040,hard_constraint=True,mean_constraint_sign='mean_B_T/0.040-1 >= 0',area_weights_normalized=True,checks=checks,wall_s=time.perf_counter()-t)
    write('results/gradient_validation.json',result);write('results/start_check_mean40.json',result);print(json.dumps(result),flush=True);assert passed
   elif a.mode=='optimize':
    assert json.loads((ROOT/'results/gradient_validation.json').read_text())['passed'];assert not(ROOT/'results/optimizer_result.json').exists()
    from run_mean_constrained import main as run;run()
   else:
    import validate_final
    sys.argv=['validate_final.py','--case',a.case];validate_final.main()
 finally:lock.unlink(missing_ok=True)
if __name__=='__main__':main()
