import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
import json
import numpy as np
import ngsolve as ng
from shape_adjoint import ShapeEvaluator
from case_spec import layout
from telemetry import ROOT,atomic_json,emit
req=json.loads((ROOT/'request.json').read_text());theta=np.array(req['angles_rad'])
with ng.TaskManager():
 ev=ShapeEvaluator(mesh_path=req.get('mesh_path'),base_angles=theta,epoch='state',h_factor=req.get('h_factor',.65),L_mm=req.get('L_mm',960))
 J,g,r=ev.evaluate(theta,req['label'],req.get('gradient',False),True)
 P=ROOT/'state';P.mkdir();ev.mesh.ngmesh.Save(str(P/'mesh.vol'));ev.u.Save(str(P/'solution.sol'))
 _,m,B=ev.metrics();np.savez_compressed(P/'ROI.npz',B_T=B,weights=ev.weights,coordinates_mm=ev.coordinates_mm)
 r.update(layout=layout(ev.config,np.rad2deg(theta)),outer_angle_deg=ev.config['outer_angle']['actual_deg'],ndof=ev.fes.ndof,elements=ev.mesh.ne,mean_margin_T=m['mean_B_T']-.06,mean_feasible=m['mean_B_T']>=.06,geometry_guard=ev.config['geometry_guard'])
 atomic_json(P/'result.json',r);atomic_json(ROOT/'results/result.json',r);emit('worker_complete',mean_mT=r['mean_B_T']*1000,weighted_RMS_ppm=r['weighted_RMS_ppm'])
