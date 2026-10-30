import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
import json,argparse,traceback
from pathlib import Path
import numpy as np
import ngsolve as ng
from forward3d import Runner,dump,utc
from roi_objective import analyze
R=Path(__file__).resolve().parents[1];request=json.loads((R/'request.json').read_text(encoding='utf8'))
args=argparse.Namespace(tag='state',order=request.get('order',4),scale=request.get('scale',1.3),extent=request.get('extent',480.),mesh_from=None,max_dof=2500000,threads=request.get('threads',16))
ng.SetNumThreads(args.threads);runner=Runner(args)
try:
 with ng.TaskManager():runner.run()
 d=R/'runs/state';r=json.loads((d/'result.json').read_text(encoding='utf8'));a=np.load(d/'ROI.npz');m=analyze(a['B_T'],a['weights'],a['points_mm'],slope_weight=.4)
 assert r['complete'] and r['nonlinear_relative_residual']<1e-12
 cfg=json.loads((R/'config/case3d.json').read_text(encoding='utf8'));floor=float(cfg['mean_floor_T'])
 m.update(center_mT=r['center_Bnorm_mT'],center_Bxyz_mT=r['center_Bxyz_mT'],angles10_rad=request['x_rad'],angles10_deg=np.rad2deg(request['x_rad']).tolist(),depth_mm=r['depth_mm'],DOF=r['DOF'],nonlinear_residual=r['nonlinear_relative_residual'],timing_s=r['timing_s'],total_s=r['Python_entry_total_s'],Newton_updates=r['Newton_updates'],CG_iterations=r['CG_iterations_total'],BDDC_refreshes=r['BDDC_refreshes'],source_folder=str(R),accuracy={'order':args.order,'scale':args.scale,'extent':args.extent},mean_floor_T=floor,mean_margin_mT=m['mean_mT']-floor*1000,mean_feasible=m['mean_mT']>=floor*1000-1e-9,minimum_gap_mm=cfg['layout']['minimum_inner_clearance_mm'],geometry_guard=cfg['geometry_guard'],utc=utc())
 dump(R/'fit_result.json',m);runner.emit('field_evaluation_complete',mean_mT=m['mean_mT'],weighted_RMS_ppm=m['weighted_RMS_ppm'],mean_margin_mT=m['mean_margin_mT'])
except BaseException as e:
 runner.stop.set();runner.watch.join();dump(runner.out/'failure.json',{'utc':utc(),'error':repr(e),'timing_s':dict(runner.times)})
 (runner.out/'failure.log').write_text(traceback.format_exc(),encoding='utf8');runner.emit('failed',error=repr(e));raise
