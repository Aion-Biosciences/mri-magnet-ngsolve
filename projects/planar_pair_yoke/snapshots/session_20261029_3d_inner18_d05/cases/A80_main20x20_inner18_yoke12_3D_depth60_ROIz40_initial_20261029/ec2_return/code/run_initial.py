"""One authorized cold 3D initial solve; no optimizer and no mean-field floor."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
import json,traceback,argparse
from pathlib import Path
import numpy as np
import ngsolve as ng
from forward3d import Runner,dump,field,evaluate,utc
from roi_objective import analyze
R=Path(__file__).resolve().parents[1]
request=json.loads((R/'request.json').read_text());cfg=json.loads((R/'config/case3d.json').read_text())
assert request['initial_only'] and cfg['execution']['optimization_authorized'] is False
assert cfg['mean_floor_T'] is None
args=argparse.Namespace(tag='initial',order=request['order'],scale=request['scale'],extent=request['extent'],mesh_from=None,max_dof=2000000,threads=request['threads'])
ng.SetNumThreads(args.threads);runner=Runner(args)
try:
 with ng.TaskManager():
  runner.run()
  d=R/'runs/initial';r=json.loads((d/'result.json').read_text());a=np.load(d/'ROI.npz')
  assert r['complete'] and r['nonlinear_relative_residual']<1e-12
  m=analyze(a['B_T'],a['weights'],a['points_mm'],slope_weight=request['slope_weight'])
  m.update(center_mT=r['center_Bnorm_mT'],center_Bxyz_mT=r['center_Bxyz_mT'],angles10_rad=request['x_rad'],angles10_deg=np.rad2deg(request['x_rad']).tolist(),depth_mm=r['depth_mm'],DOF=r['DOF'],nonlinear_residual=r['nonlinear_relative_residual'],timing_s=r['timing_s'],total_s=r['Python_entry_total_s'],Newton_updates=r['Newton_updates'],CG_iterations=r['CG_iterations_total'],BDDC_refreshes=r['BDDC_refreshes'],accuracy={'order':args.order,'scale':args.scale,'extent':args.extent},mean_floor_T=None,status='INITIAL_3D_FIELD_COMPLETE_OPTIMIZATION_PENDING_MEAN_FLOOR',utc=utc())
  dump(R/'fit_result.json',m)
  runner.emit('map_sampling',mean_mT=m['mean_mT'],weighted_RMS_ppm=m['weighted_RMS_ppm'])
  B=field(runner.mesh,runner.phi,cfg,runner.inv)
  xs=np.linspace(-52,52,521);zs=np.linspace(-16,64,401);xx,zz=np.meshgrid(xs,zs)
  pts=np.column_stack([xx.ravel(),np.zeros(xx.size),zz.ravel()])
  values=evaluate(B,runner.mesh,pts)
  np.savez_compressed(R/'output/central_plane_map.npz',x_mm=xs,z_mm=zs,B_T=values.reshape(len(zs),len(xs),3))
  runner.emit('initial_evaluation_complete_waiting_for_mean_floor',mean_mT=m['mean_mT'],weighted_RMS_ppm=m['weighted_RMS_ppm'])
  print(json.dumps(m),flush=True)
except BaseException as e:
 runner.stop.set();runner.watch.join()
 dump(runner.out/'failure.json',{'utc':utc(),'error':repr(e),'timing_s':dict(runner.times)})
 (runner.out/'failure.log').write_text(traceback.format_exc(),encoding='utf8');runner.emit('failed',error=repr(e));raise
