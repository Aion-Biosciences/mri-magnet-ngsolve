from pathlib import Path
import sys,json,numpy as np
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
import ngsolve as ng
from solve_initial import B
P=R/'final_checks/cold/state';r=json.loads((P/'result.json').read_text())
m=ng.Mesh(str(P/'mesh.vol'));u=ng.GridFunction(ng.H1(m,order=3,dirichlet='outer'));u.Load(str(P/'solution.sol'))
center=np.array(B(u)(m(0.,.040)));assert np.max(abs(center-np.array(r['center_Bx_Bz_T'])))<1e-10
(R/'output/map_field_consistency.json').write_text(json.dumps({'center_vector_T':center.tolist(),'saved_center_vector_T':r['center_Bx_Bz_T'],'max_difference_T':float(np.max(abs(center-np.array(r['center_Bx_Bz_T']))))}))
x,z=np.meshgrid(np.linspace(-52,52,869),np.linspace(-14,60,619));v=np.asarray(B(u)(m(x.ravel()*.001,z.ravel()*.001))).reshape((*x.shape,2))
np.savez_compressed(R/'output/field_map.npz',x_mm=x,z_mm=z,vectors=v)
print(json.dumps({'event':'final_map_data_ready','shape':list(v.shape)}))
