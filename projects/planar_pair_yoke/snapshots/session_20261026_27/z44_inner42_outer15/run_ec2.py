"""Entry point for an already authorized existing CPU environment.
No installs, credentials, cloud API calls, or process launching.
Run from a copied/extracted writable unique experiment folder.
"""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
from pathlib import Path
import argparse,sys,json,time,datetime,hashlib
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'code'))
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--mode',choices=['check-start','optimize','validate'],required=True)
    ap.add_argument('--threads',type=int,default=1)
    ap.add_argument('--case',choices=['base','refined','expanded'])
    ap.add_argument('--cold',action='store_true')
    a=ap.parse_args()
    if a.threads<1:ap.error('Positive thread count required')
    if a.mode=='validate' and a.case is None:ap.error('--case required')
    os.chdir(ROOT)
    for d in ('results','logs','checkpoints','plots'):(ROOT/d).mkdir(exist_ok=True)
    lock=ROOT/'RUNNING.lock'
    try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    except FileExistsError:raise RuntimeError('Existing RUNNING.lock: confirm previous process exited before manual recovery;do not duplicate')
    os.write(fd,json.dumps({'pid':os.getpid(),'UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'mode':a.mode}).encode());os.close(fd)
    try:
        cfgpath=ROOT/'config/optimization.json'
        cfg=json.loads(cfgpath.read_text());cfg['threads']=a.threads
        cfg['resource_policy']='NGSolve TaskManager threads from CLI;BLAS1;single numerical process'
        cfgpath.write_text(json.dumps(cfg,indent=2)+'\n')
        import ngsolve as ng
        import numpy as np
        from native_backend import evaluation_threads
        from homogeneity_engine import HomogeneityEngine
        import run_polar_continuation as runner
        # Imports explicitly retain BLAS1 and defaultNG1. SetNG threads only now.
        if a.mode=='check-start':
            started=time.perf_counter()
            with evaluation_threads(a.threads,task_manager=True):
                o=json.loads((ROOT/'config/optimization.json').read_text())
                e=HomogeneityEngine(initial_solution='' if a.cold else o['initial_solution'])
                e.phase='ec2_start_reproduction'
                q=np.asarray(o['initial_parameters'])
                J,g,r=e.evaluate_uniformity(q,gradient=True,cold=a.cold)
                expected=json.loads((ROOT/'reference/pre_continuation_candidate.json').read_text())['record']
                rmsdiff=r['RMS_ppm']-expected['RMS_ppm'];bdiff=(r['mean_B_T']-expected['mean_B_T'])*1000
                p=np.r_[np.arctan2(q[21:],q[:21]),np.minimum(3,np.hypot(q[:21],q[21:]))]
                data=dict(mode='cold' if a.cold else 'saved-state warm',NGSolve=ng.__version__,
                    threads=a.threads,BLAS_threads=1,task_manager=True,ndof=e.fes.ndof,
                    RMS_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,center_mT=r['center_Bmag_T']*1000,
                    RMS_difference_ppm=rmsdiff,mean_difference_mT=bdiff,
                    relative_residual=r['state_solve']['final_relative_residual'],
                    projected_polar_gradient_inf_scaled=runner.pg(p,runner.chain(p,g)*o['objective_scale']),
                    elapsed_setup_forward_gradient_s=time.perf_counter()-started,
                    scope='FES/ROI/setup +forward +42source-tangent gradient;excludes Python startup and output serialization',
                    source_gradient=g.tolist(),evaluation_record=r,same_physics=True)
                data['passed']=abs(rmsdiff)<=.05 and abs(bdiff)<=.001 and data['relative_residual']<2e-14 and e.fes.ndof==676060
                filename=f"start_check_{data['mode'].split('-')[0]}_threads{a.threads}_{int(time.time())}.json"
                (ROOT/'results'/filename).write_text(json.dumps(data,indent=2)+'\n')
                print(json.dumps(data),flush=True)
                if not data['passed']:raise RuntimeError('Start reproduction failed;do not optimize until diagnosed')
        elif a.mode=='optimize':
            checks=[json.loads(p.read_text()) for p in (ROOT/'results').glob('start_check_*.json')]
            if not any(v.get('passed') for v in checks):raise RuntimeError('Successful start reproduction required before optimization')
            if (ROOT/'results/optimizer_result.json').exists():raise RuntimeError('Refuse overwrite finished optimization')
            with evaluation_threads(a.threads,task_manager=True):runner.main()
        else:
            import validate_final
            sys.argv=['validate_final.py','--case',a.case]
            with evaluation_threads(a.threads,task_manager=True):validate_final.main()
    finally:
        lock.unlink(missing_ok=True)
if __name__=='__main__':main()
