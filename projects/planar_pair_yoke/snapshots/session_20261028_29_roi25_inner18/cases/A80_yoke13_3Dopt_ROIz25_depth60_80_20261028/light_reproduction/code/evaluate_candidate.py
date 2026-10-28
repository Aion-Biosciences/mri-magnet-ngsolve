import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
import json,time,argparse
from pathlib import Path
import numpy as np
import ngsolve as ng
from forward3d import Runner,dump
from roi_objective import analyze
R=Path(__file__).resolve().parents[1];request=json.loads((R/'request.json').read_text())
args=argparse.Namespace(tag='state',order=request.get('order',4),scale=request.get('scale',1.3),extent=request.get('extent',480.),mesh_from=None,max_dof=2000000,threads=request.get('threads',8))
ng.SetNumThreads(args.threads);runner=Runner(args)
try:
 with ng.TaskManager():runner.run()
except BaseException:
 runner.stop.set();runner.watch.join();raise
d=R/'runs/state';r=json.loads((d/'result.json').read_text());a=np.load(d/'ROI.npz');m=analyze(a['B_T'],a['weights'],a['points_mm'])
assert r['complete'] and r['nonlinear_relative_residual']<1e-12
m.update(center_mT=r['center_Bnorm_mT'],angles4_rad=request['x_rad'],angles4_deg=np.rad2deg(request['x_rad']).tolist(),depth_mm=r['depth_mm'],DOF=r['DOF'],nonlinear_residual=r['nonlinear_relative_residual'],timing_s=r['timing_s'],total_s=r['Python_entry_total_s'],Newton_updates=r['Newton_updates'],CG_iterations=r['CG_iterations_total'],BDDC_refreshes=r['BDDC_refreshes'],source_folder=str(R),accuracy={'order':args.order,'scale':args.scale,'extent':args.extent},mean_floor_T=None)
dump(R/'fit_result.json',m);print(json.dumps(m),flush=True)
