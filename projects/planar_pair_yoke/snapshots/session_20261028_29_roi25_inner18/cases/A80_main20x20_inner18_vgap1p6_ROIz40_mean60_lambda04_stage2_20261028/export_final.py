from pathlib import Path
import sys,json
import numpy as np
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
import ngsolve as ng
from solve_initial import B
P=R/'validation/base/evaluations/final_cold'
m=ng.Mesh(str(P/'mesh.vol'));u=ng.GridFunction(ng.H1(m,order=3,dirichlet='outer'));u.Load(str(P/'solution.sol'))
x,z=np.meshgrid(np.linspace(-48,48,801),np.linspace(-12,60,601));v=np.asarray(B(u)(m(x.ravel()*.001,z.ravel()*.001))).reshape((*x.shape,2))
np.savez_compressed(R/'output/field_map.npz',x_mm=x,z_mm=z,vectors=v)
print(json.dumps(dict(event='map_data_ready',shape=v.shape)))
