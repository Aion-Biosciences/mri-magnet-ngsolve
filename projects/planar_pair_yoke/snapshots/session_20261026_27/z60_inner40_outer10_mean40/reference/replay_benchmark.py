"""Controlled replay of three existing optimizer states; no optimization."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import sys,json,time,argparse
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
ap=argparse.ArgumentParser();ap.add_argument('--mode',choices=['replay'],required=True);ap.add_argument('--threads',type=int,required=True);a=ap.parse_args();os.chdir(R)
lock=R/'RUNNING.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,str(os.getpid()).encode());os.close(fd)
try:
 import numpy as np
 from homogeneity_engine import HomogeneityEngine
 from native_backend import evaluation_threads
 saved=[json.loads(x) for x in (R/'reference/optimizer_evaluations.jsonl').read_text().splitlines()]
 indices=[0,len(saved)//2,len(saved)-1];records=[];started=time.perf_counter()
 with evaluation_threads(a.threads,task_manager=True):
  e=HomogeneityEngine(initial_solution='results/initial_savedmesh.sol');e.phase='controlled_replay'
  for idx in indices:
   J,g,r=e.evaluate_uniformity(np.asarray(saved[idx]['parameters']),gradient=True)
   from roundoff_gate import accepted
   state=r['state_solve'];assert r['strength_constraints_passed'] and (state['final_relative_residual']<2e-14 or state.get('roundoff_limited_accepted',False) and accepted(state['roundoff_evidence']))
   assert abs(r['RMS_ppm']-saved[idx]['RMS_ppm'])<1e-5
   records.append(dict(original_evaluation=saved[idx]['evaluation'],gradient=g.tolist(),record=r))
   print(json.dumps(dict(stage='replay_point_done',threads=a.threads,original_evaluation=saved[idx]['evaluation'],CV_ppm=r['RMS_ppm'],total_s=r['total_s'])),flush=True)
 out=dict(threads=a.threads,BLAS_threads=1,scope='Same initial, middle optimizer and restored final states; same all-right solved initial field; includes setup and complete objective/mean gradients. No optimizer restart',selected_original_evaluations=[saved[i]['evaluation'] for i in indices],total_s=time.perf_counter()-started,records=records,passed=True)
 p=R/'results/replay.json';tmp=p.with_suffix('.pending');tmp.write_text(json.dumps(out,indent=2)+'\n');os.replace(tmp,p)
finally:lock.unlink(missing_ok=True)
