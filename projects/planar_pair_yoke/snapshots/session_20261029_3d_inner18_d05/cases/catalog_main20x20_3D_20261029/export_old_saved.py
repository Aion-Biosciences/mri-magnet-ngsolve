"""Evaluate an existing 3D solution for catalog display; no solve/remesh."""
import os,sys,json,time,hashlib
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
sys.dont_write_bytecode=True
from pathlib import Path
import numpy as np
R=Path(__file__).resolve().parent
ident=sys.argv[1];c=next(c for c in json.loads((R/'cases.json').read_text(encoding='utf-8')) if c['id']==ident)
source=Path(c['source']);sys.path.insert(0,str(source/'code'))
from forward3d import field,evaluate
from material_inverse import InverseSteel
import ngsolve as ng
ng.SetNumThreads(2)
D=Path(c['field_folder']);cfg=json.loads((source/'config/case3d.json').read_text(encoding='utf-8-sig'));r=json.loads((D/'result.json').read_text(encoding='utf-8'))
out=R/'data'/ident;t=time.perf_counter()
with ng.TaskManager():
 mesh=ng.Mesh(str(D/'mesh.vol'));fes=ng.H1(mesh,order=r['order'],dirichlet='outer');phi=ng.GridFunction(fes);phi.Load(str(D/'potential.sol'));B=field(mesh,phi,cfg,InverseSteel())
 x=np.linspace(-52,52,521);z=np.linspace(-16,100,581);xx,zz=np.meshgrid(x,z);p=np.c_[xx.ravel(),np.zeros(xx.size),zz.ravel()]
 values=evaluate(B,mesh,p).reshape(len(z),len(x),3)
 center=float(np.linalg.norm(evaluate(B,mesh,[[0,0,90]])[0])*1000)
 m=json.loads((out/'metrics.json').read_text(encoding='utf-8'));assert abs(center-m['center_mT'])<1e-8,(center,m['center_mT'])
 np.savez_compressed(out/'map.npz',x_mm=x,z_mm=z,B_T=values)
 (out/'saved_field_check.json').write_text(json.dumps(dict(center_mT=center,center_error_mT=center-m['center_mT'],finite=bool(np.isfinite(values).all()),threads=2,elapsed_s=time.perf_counter()-t,FEM_solves=0,mesh_generation=0,source_mesh=str(D/'mesh.vol'),source_potential=str(D/'potential.sol')),indent=2),encoding='utf-8')
print(json.dumps(dict(id=ident,center_mT=center,elapsed_s=time.perf_counter()-t,FEM_solves=0)),flush=True)
