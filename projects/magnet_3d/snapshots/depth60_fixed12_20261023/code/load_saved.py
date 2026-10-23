"""Load a physical 3D scalar potential; read-only with respect to saved runs."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import json
from pathlib import Path
import numpy as np
import ngsolve as ng
from material_inverse import InverseSteel,MU0
ROOT=Path(__file__).resolve().parents[1]
class SavedField:
    def __init__(self,tag):
        self.run=ROOT/'runs'/tag;self.result=json.loads((self.run/'result.json').read_text());self.model=json.loads((self.run/'model.json').read_text())
        self.config=json.loads((ROOT/'config/case3d.json').read_text())
        self.mesh=ng.Mesh(str(self.run/'mesh.vol'));self.fes=ng.H1(self.mesh,order=self.result['settings']['order'],dirichlet='outer')
        self.phi=ng.GridFunction(self.fes);self.phi.Load(str(self.run/'potential.sol'));self.inverse=InverseSteel()
        h=ng.sqrt(ng.grad(self.phi)*ng.grad(self.phi)+1e-16);directions=self.model['geometry']['directions_xyz']
        mu=self.mesh.MaterialCF({'steel':self.inverse.cf(h)/h,**{n:MU0*1.05 for n in directions}},default=MU0)
        br=self.mesh.MaterialCF({n:ng.CF(tuple(self.config['Br_T']*np.array(d))) for n,d in directions.items()},default=ng.CF((0,0,0)))
        self.field=(-mu*ng.grad(self.phi)+br).Compile()
    def values(self,xyz):
        xyz=np.asarray(xyz).reshape(-1,3)*.001;rows=[]
        for k in range(0,len(xyz),20000):
            p=xyz[k:k+20000];rows.append(np.asarray(self.field(self.mesh(p[:,0],p[:,1],p[:,2]))).reshape(-1,3))
        return np.concatenate(rows)

