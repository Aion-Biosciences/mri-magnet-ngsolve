"""Meaningful reuse regression: changing values, then graph and free-mask changes."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[k]='1'
from pathlib import Path
import json
import numpy as np
import ngsolve as ng
from netgen.occ import unit_cube
import cache_bddc

ng.SetNumThreads(1);cache_bddc.load();cache_bddc.reset_stats()
mesh=ng.Mesh(unit_cube.GenerateMesh(maxh=.55))
fes=ng.H1(mesh,order=4,dirichlet='left')
phi=ng.GridFunction(fes);u=fes.TrialFunction();alpha=ng.Parameter(.3)
energy=.5*ng.InnerProduct(ng.grad(u),ng.grad(u))+.25*alpha*ng.InnerProduct(ng.grad(u),ng.grad(u))**2
stock=ng.BilinearForm(fes,symmetric=True);stock+=ng.SymbolicEnergy(energy)
cached=ng.BilinearForm(fes,symmetric=True);cached+=ng.SymbolicEnergy(energy)
ps=ng.Preconditioner(stock,'bddc');pc=ng.Preconditioner(cached,'cache_bddc')
rows=[];last=None

def compare(label,scale):
    global last
    phi.Set(scale*ng.x*ng.y*(1+ng.z))
    with ng.TaskManager():
        stock.AssembleLinearization(phi.vec);cached.AssembleLinearization(phi.vec)
        v=phi.vec.CreateVector();v.FV().NumPy()[:]=np.random.default_rng(44).normal(size=fes.ndof)
        v.FV().NumPy()[~np.asarray(fes.FreeDofs(),bool)]=0
        avs=v.CreateVector();avc=v.CreateVector();pvs=v.CreateVector();pvc=v.CreateVector()
        avs.data=stock.mat*v;avc.data=cached.mat*v;pvs.data=ps.mat*v;pvc.data=pc.mat*v
    errors={name:float(np.linalg.norm(c.FV().NumPy()-s.FV().NumPy())/np.linalg.norm(s.FV().NumPy()))
            for name,s,c in [('matrix',avs,avc),('preconditioner',pvs,pvc)]}
    assert errors['matrix']<1e-12 and errors['preconditioner']<1e-10,errors
    change=None
    if last is not None and len(last)==fes.ndof:
        change=float(np.linalg.norm(pvc.FV().NumPy()-last)/np.linalg.norm(last))
        assert change>1e-5,'Factorization did not track changed tangent'
    last=pvc.FV().NumPy().copy()
    row=dict(label=label,ndof=fes.ndof,errors=errors,change_from_previous=change,cache=cache_bddc.stats())
    rows.append(row);print(json.dumps(row),flush=True)

for i in range(3):compare(f'values_{i}',.15*(i+1))
assert cache_bddc.stats()['cold_builds']==1 and cache_bddc.stats()['refactors']==2
mesh.Refine();fes.Update();phi.Update()
compare('new_graph',.6)
assert cache_bddc.stats()['invalidations']==1
free=fes.FreeDofs()
for i in range(mesh.nv):
    if free[i]:free[i]=False;break
compare('new_free_mask',.75)
assert cache_bddc.stats()['invalidations']==2
for i in range(mesh.nv):
    if free[i]:fes.SetCouplingType(i,ng.COUPLING_TYPE.INTERFACE_DOF);break
compare('new_coupling_partition',.9)
assert cache_bddc.stats()['invalidations']==3
assert cache_bddc.stats()['graph_builds']==4 and cache_bddc.stats()['graph_reuses']==2
out=Path(__file__).resolve().parents[1]/'results/cache_bddc_smoke.json'
out.write_text(json.dumps(dict(complete=True,threads=1,BLAS_threads=1,records=rows),indent=2)+'\n')
