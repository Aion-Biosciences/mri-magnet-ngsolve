"""Scoped z60 launcher; unchanged physical kernels and bounded-polar optimizer."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import argparse,sys,json,time,datetime,csv
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'code'))
def write(path,data):
    p=ROOT/path;q=p.with_suffix('.pending');q.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n');os.replace(q,p)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--mode',choices=['check-start','optimize','validate'],required=True);ap.add_argument('--threads',type=int,default=8);ap.add_argument('--case',choices=['base','refined','expanded']);a=ap.parse_args()
    assert 1<=a.threads<=48
    os.chdir(ROOT)
    lock=ROOT/'RUNNING.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,json.dumps({'pid':os.getpid(),'mode':a.mode}).encode());os.close(fd)
    try:
        cfg=json.loads((ROOT/'config/optimization.json').read_text());cfg['threads']=a.threads;write('config/optimization.json',cfg)
        import ngsolve as ng
        import numpy as np
        from native_backend import evaluation_threads
        from homogeneity_engine import HomogeneityEngine
        import run_polar_continuation as runner
        with evaluation_threads(a.threads,task_manager=True):
            if a.mode=='check-start':
                assert not (ROOT/'results/initial_metrics.json').exists()
                started=time.perf_counter();e=HomogeneityEngine(initial_solution=cfg['initial_solution']);e.phase='z60_fresh_baseline'
                q=np.asarray(cfg['initial_parameters']);J,g,r=e.evaluate_uniformity(q,gradient=True)
                assert e.fes.ndof==676060 and r['strength_constraints_passed'] and r['state_solve']['final_relative_residual']<2e-14
                assert J>0 and r['mean_B_T']>0 and r['ROI']['center_mm']==[0.,60.]
                e.g.Save(str(ROOT/'results/initial_savedmesh.sol'));write('results/initial_metrics.json',r)
                cfg['objective_scale']=1/J;write('config/optimization.json',cfg)
                write('reference/pre_continuation_optimizer.json',dict(callback_iterations=0,objective_evaluations=0,gradient_evaluations=0,elapsed_optimizer_s=0))
                write('reference/pre_continuation_candidate.json',dict(record=r,parameters=q.tolist()))
                write('reference/pre_continuation_cold.json',dict(provenance='Fresh z60 gradient from converged z44 PDE state; warm, not cold',objective_stationarity_diagnostic=dict(source_gradient=g.tolist())))
                (ROOT/'reference/pre_continuation_history.csv').write_text('iteration\n')
                baseline_seconds=time.perf_counter()-started
                print(json.dumps(dict(stage='z60_baseline_ready',CV_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,center_mT=r['center_Bmag_T']*1000,baseline_s=baseline_seconds)),flush=True)
                # Interior probe keeps both central differences strictly feasible.
                probe=.95*q;rng=np.random.default_rng(261060);d=rng.normal(size=42);d/=np.linalg.norm(d)
                e.phase='z60_directional_gradient_validation';jp,gp,rp=e.evaluate_uniformity(probe,gradient=True);an=float(gp@d);checks=[]
                for h in [1e-3,5e-4]:
                    plus,_,rr=e.evaluate_uniformity(probe+h*d,gradient=False);minus,_,rm=e.evaluate_uniformity(probe-h*d,gradient=False)
                    fd=(plus-minus)/(2*h);error=abs(fd-an)/max(abs(fd),abs(an),1e-12)
                    checks.append(dict(h=h,analytic=an,central=fd,relative_error=error,plus_residual=rr['state_solve']['final_relative_residual'],minus_residual=rm['state_solve']['final_relative_residual']))
                passed=all(c['relative_error']<.005 and c['plus_residual']<2e-14 and c['minus_residual']<2e-14 for c in checks)
                write('results/gradient_validation.json',dict(passed=passed,ROI_center_mm=[0,60],method='Fresh central differences at feasible interior source probe, unchanged implicit sensitivities',checks=checks))
                out=dict(passed=passed,threads=a.threads,NGSolve=ng.__version__,ndof=e.fes.ndof,baseline_s=baseline_seconds,total_s=time.perf_counter()-started,CV_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,center_mT=r['center_Bmag_T']*1000,source_gradient=g.tolist(),checks=checks)
                write('results/start_check_z60.json',out);print(json.dumps(out),flush=True)
                assert passed,'Changed ROI gradient validation failed'
            elif a.mode=='optimize':
                assert json.loads((ROOT/'results/start_check_z60.json').read_text())['passed']
                assert not (ROOT/'results/optimizer_result.json').exists()
                runner.main()
            else:
                assert a.case
                import validate_final
                sys.argv=['validate_final.py','--case',a.case];validate_final.main()
    finally:lock.unlink(missing_ok=True)
if __name__=='__main__':main()
