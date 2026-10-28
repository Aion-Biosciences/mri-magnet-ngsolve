import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import json,sys
from pathlib import Path
import numpy as np
import ngsolve as ng
R=Path(__file__).resolve().parent;P=R/'independent_checks/cold/state';C=P.parent/'config/case.json'
sys.path.insert(0,str(R/'code'))
from solve_initial import B
from case_spec import layout
validation=json.loads((R/'results/independent_validation.json').read_text());assert all(r['mean_feasible'] for r in validation.values())
cfg=json.loads(C.read_text());m=json.loads((P/'result.json').read_text());ng.SetNumThreads(8)
mesh=ng.Mesh(str(P/'mesh.vol'));fes=ng.H1(mesh,order=cfg['numerics']['order'],dirichlet='outer');g=ng.GridFunction(fes);g.Load(str(P/'solution.sol'));field=B(g)
x=np.linspace(-47,47,801);z=np.linspace(-14,55,601);X,Z=np.meshgrid(x,z)
values=np.asarray(field(mesh(X.ravel()*.001,Z.ravel()*.001))).reshape(len(z),len(x),2)
np.savez_compressed(R/'output/field2d_plot.npz',x_mm=x,z_mm=z,B_T=values)
angles=m['angles_deg'];plan=layout(cfg,angles)
inner_top=max(p[1] for s in plan['solids'] if s['name'].startswith('mag_inner_') for p in s['vertices_mm'])
main_top=max(p[1] for s in plan['solids'] if s['name'] in ['mag_left','mag_right'] for p in s['vertices_mm'])
cfg['geometry_mm']['inner_top_mm']=inner_top
cfg['ROI']['height_reference'].update(magnet_top_z_mm=max(inner_top,main_top),distance_above_magnet_top_mm=35-max(inner_top,main_top),inner_top_z_mm=inner_top,main_highest_z_mm=main_top)
cfg['final_state_note']='Exact final polygons and angles; descriptive top heights recomputed from final vertices. Original solver config retained under independent_checks/cold/config.'
cfg['angles']['final_deg_left_to_right']=angles
summary=dict(metrics=m,case=cfg,layout=plan,angles_deg=angles,main_angles_deg=cfg['magnet']['main_magnetization_angles_deg'],mean_threshold_passed_all=True,independent_validation=validation)
(R/'output/field2d_summary.json').write_text(json.dumps(summary,indent=2))
(R/'output/final_configuration.json').write_text(json.dumps(cfg,indent=2))
np.savetxt(R/'output/final_inner_parameters.csv',np.column_stack((np.arange(1,7),cfg['geometry_mm']['inner_centers_xz_mm'],cfg['geometry_mm']['inner_sizes_mm'],angles,np.ones(6))),delimiter=',',header='magnet_id,x_mm,z_mm,size_mm,body_and_magnetization_angle_deg,N40_scale',comments='')
print('Verified 2D plot arrays and final exact configuration saved')
