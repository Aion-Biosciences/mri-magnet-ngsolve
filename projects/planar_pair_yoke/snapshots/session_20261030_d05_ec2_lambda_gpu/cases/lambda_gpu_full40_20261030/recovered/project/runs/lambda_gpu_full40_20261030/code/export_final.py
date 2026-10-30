"""Saved-state postprocessing only: no new FEM solve."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import json,csv,datetime
import numpy as np
import ngsolve as ng
from forward3d import field,evaluate,rings,dump
from material_inverse import InverseSteel
from roi_objective import analyze
from air_roi import interfering_materials
R=Path(__file__).resolve().parents[1];v=json.loads((R/'results/final_validation.json').read_text(encoding='utf8'));ref=v['reference'];S=Path(ref['source_folder']);cfg=json.loads((S/'config/case3d.json').read_text(encoding='utf8'));D=S/'runs/state';r=json.loads((D/'result.json').read_text(encoding='utf8'))
ng.SetNumThreads(16)
with ng.TaskManager():
 mesh=ng.Mesh(str(D/'mesh.vol'));fes=ng.H1(mesh,order=r['order'],dirichlet='outer');phi=ng.GridFunction(fes);phi.Load(str(D/'potential.sol'));B=field(mesh,phi,cfg,InverseSteel())
 xs=np.linspace(-52,52,521);zs=np.linspace(-16,59,376);xx,zz=np.meshgrid(xs,zs);points=np.column_stack([xx.ravel(),np.zeros(xx.size),zz.ravel()]);values=evaluate(B,mesh,points)
 np.savez_compressed(R/'output/final_central_plane_map.npz',x_mm=xs,z_mm=zs,B_T=values.reshape(len(zs),len(xs),3))
 zz=np.linspace(20,50,301);axis_points=np.column_stack([zz*0,zz*0,zz]);bv=evaluate(B,mesh,axis_points);mag=np.linalg.norm(bv,axis=1)
 derivatives=[]
 for h in [.05,.1,.2]:
  plus=axis_points.copy();minus=axis_points.copy();plus[:,2]+=h;minus[:,2]-=h
  derivatives.append((np.linalg.norm(evaluate(B,mesh,plus),axis=1)-np.linalg.norm(evaluate(B,mesh,minus),axis=1))/(2*h*.001))
 np.savetxt(R/'output/final_axis.csv',np.column_stack([zz,bv*1000,mag*1000,*derivatives]),delimiter=',',header='z_mm,Bx_mT,By_mT,Bz_mT,Bnorm_mT,dBnorm_dz_h005_T_m,dBnorm_dz_h010_T_m,dBnorm_dz_h020_T_m',comments='')
 scans=[];invalid=[]
 for height in np.arange(20.,51.):
  hit=interfering_materials(cfg,height)
  if hit:
   a={k:float('nan') for k in ['mean_mT','residual_RMS_ppm','residual_RMS_mT','total_RMS_ppm','total_RMS_mT','slope_RMS_ppm','weighted_RMS_ppm','gx_T_m','gz_T_m']};invalid.append(dict(z_mm=float(height),materials=hit))
  else:
   p,w=rings(z=height);vals=evaluate(B,mesh,p);a=analyze(vals,w,p,slope_weight=.4)
   if height==35.:
    saved=np.load(D/'ROI.npz');assert np.array_equal(p,saved['points_mm']) and np.array_equal(w,saved['weights'])
    canonical=analyze(saved['B_T'],saved['weights'],saved['points_mm'],slope_weight=.4)
    assert abs(a['mean_mT']-canonical['mean_mT'])<1e-9
    assert max(abs(a[k]-canonical[k]) for k in ['residual_RMS_ppm','total_RMS_ppm','weighted_RMS_ppm'])<1e-5
    dump(R/'validation/ROI_saved_sample_reuse.json',dict(height_mm=35.,source=str(D/'ROI.npz'),source_SHA256=__import__('hashlib').sha256((D/'ROI.npz').read_bytes()).hexdigest(),reason='Reuse original independently verified quadrature samples at optimization height; other heights use same saved potential. No new FEM solve or changed solver tolerance.',resampling_difference={k:a[k]-canonical[k] for k in ['mean_mT','residual_RMS_ppm','total_RMS_ppm','weighted_RMS_ppm']}))
    a=canonical
  a.update(ROI_center_z_mm=height,valid_air_ROI=int(not hit),intersecting_materials='|'.join(hit));scans.append(a)
 with (R/'output/final_ROI_height_scan.csv').open('w',newline='') as f:
  keys=['ROI_center_z_mm','valid_air_ROI','intersecting_materials','mean_mT','residual_RMS_ppm','residual_RMS_mT','total_RMS_ppm','total_RMS_mT','slope_RMS_ppm','weighted_RMS_ppm','gx_T_m','gz_T_m'];wr=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore');wr.writeheader();wr.writerows(scans)
 center=np.linalg.norm(evaluate(B,mesh,np.array([[0.,0.,35.]]))[0])*1000;assert abs(center-ref['center_mT'])<1e-8
 dump(R/'output/final_config.json',cfg);dump(R/'output/final_metrics.json',ref)
 dump(R/'validation/postprocess_checks.json',dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),center_difference_mT=center-ref['center_mT'],all_map_values_finite=bool(np.isfinite(values).all()),axis_derivative_halfsteps_mm=[.05,.1,.2],derivative_h005_h010_RMS_difference_T_m=float(np.sqrt(np.mean((derivatives[0]-derivatives[1])**2))),derivative_h005_h010_max_difference_T_m=float(np.max(abs(derivatives[0]-derivatives[1]))),ROI_height_scan_range_mm=[20,50],scan_step_mm=1,invalid_scan_ROIs=invalid,highest_physical_solid_z_mm=max(p[1] for s in cfg['layout']['solids'] for p in s['vertices_mm']),scope='Height scans use one design optimized only at z35; material-intersecting area ROIs are invalid/NaN, not mixed air/material averages'))
print('Saved-state map/axis/ROI-height scan complete',flush=True)
