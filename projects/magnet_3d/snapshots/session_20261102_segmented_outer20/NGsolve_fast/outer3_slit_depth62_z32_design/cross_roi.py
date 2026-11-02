"""Cross-evaluate two verified designs at both ROIs using saved fields only."""
import copy,csv,json,sys,time
from pathlib import Path
import numpy as np
import ngsolve as ng
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_slit_depth62_z32_20261102_v1'
sys.path.insert(0,str(R/'code'))
from forward3d import field
from material_inverse import InverseSteel
from roi_objective import roi_points,analyze
read=lambda p:json.loads(p.read_text());ng.SetNumThreads(1);start=time.perf_counter();rows=[]
for name,label in [('opt_outer3_slit_depth62_z36_20261101_v1','previous_z36_provisional'),(R.name,'new_z32_selected')]:
 root=P/'runs'/name/'results/endpoint_cold';cfg=read(root/'case3d.json');e=read(root/'endpoint.json');assert e['accepted']
 mesh=ng.Mesh(str(root/'mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer');phi=ng.GridFunction(fes);phi.Load(str(root/'potential.sol'))
 with ng.TaskManager():
  Bcf=field(mesh,phi,cfg,InverseSteel())
  for z in (32.,36.):
   c=copy.deepcopy(cfg);c['ROI']['center_mm']=[0.,z];c['ROI']['center_xyz_mm']=[0.,0.,z]
   pts,w=roi_points(c);B=np.asarray(Bcf(mesh(*(pts*.001).T))).reshape(-1,3);m=analyze(B,w,pts,c['objective'])
   rows.append(dict(design=label,source_run=name,ROI_center_z_mm=z,order=4,**m))
out=dict(passed=True,new_field_solves=0,same_ROI_definition_except_height=True,rows=rows,elapsed_s=time.perf_counter()-start,
 limitations='Both designs compared on their own validated cold p4 meshes; previous z36 design was numerically stopped and is provisional. Cross evaluation does not certify either design as optimal.')
(R/'output/ROI_cross_comparison.json').write_text(json.dumps(out,indent=2)+'\n')
keys=['design','source_run','ROI_center_z_mm','order','mean_mT','total_RMS_ppm','residual_RMS_ppm','gx_T_m','gy_T_m','gz_T_m','gradient_norm_T_m','J']
with (R/'output/ROI_cross_comparison.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore');w.writeheader();w.writerows(rows)
print(json.dumps({'complete':True,'rows':[{k:r[k] for k in keys} for r in rows],'new_field_solves':0}))
