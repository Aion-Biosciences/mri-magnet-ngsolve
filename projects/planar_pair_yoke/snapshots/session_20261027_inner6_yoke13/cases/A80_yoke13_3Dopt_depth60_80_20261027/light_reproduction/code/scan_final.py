import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import sys,json,csv,time
import numpy as np
import ngsolve as ng
from forward3d import field,evaluate,rings
from material_inverse import InverseSteel
from roi_objective import analyze
R=Path(__file__).resolve().parents[1];depth=int(sys.argv[1]);V=R/f'depth{depth}/final_checks';cfg=json.loads((V/'config/case3d.json').read_text());ng.SetNumThreads(8);start=time.monotonic();allrows={}
for label,order in [('p4',4),('base',3)]:
 P=V/'runs'/label;mesh=ng.Mesh(str(P/'mesh.vol'));fes=ng.H1(mesh,order=order,dirichlet='outer');u=ng.GridFunction(fes);u.Load(str(P/'potential.sol'));B=field(mesh,u,cfg,InverseSteel());rows=[]
 for z in range(20,51):
  p,w=rings(z=float(z));r=analyze(evaluate(B,mesh,p),w,p);r.update(z_mm=z,ROI_definition='Areaweighted15x3mm ellipse translated to current z on y0; refitted actual mean and affine slope at each height')
  rows.append(r)
 allrows[label]=rows
out=V/'output';keys=['z_mm','mean_mT','gx_T_m','gz_T_m','residual_RMS_ppm','slope_RMS_ppm','total_RMS_ppm','weighted_RMS_ppm','residual_RMS_mT','slope_RMS_mT','total_RMS_mT']
with (out/'ROI_height_scan.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows({k:r[k] for k in keys} for r in allrows['p4'])
summary={'depth_mm':depth,'optimized_height_mm':35,'scan_centers_mm':list(range(20,51)),'rows':allrows['p4'],'comparison_rows':allrows['base'],'adopted':'p4','comparison':'p3','scope':'Postprocessing of one final design; only fixedz35 optimized. Reference central plane, not volumeROI.','max_p4_p3_residual_difference_ppm':max(abs(a['residual_RMS_ppm']-b['residual_RMS_ppm']) for a,b in zip(allrows['p4'],allrows['base'])),'elapsed_s':time.monotonic()-start}
(out/'ROI_height_scan.json').write_text(json.dumps(summary,indent=2));print(json.dumps({k:v for k,v in summary.items() if k not in ['rows','comparison_rows']}))
