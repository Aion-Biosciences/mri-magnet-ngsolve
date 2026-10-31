"""Tiny validation of timing-only BFI wrapper, real nonlinear material regions."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
import json,time
from pathlib import Path
import numpy as np
import ngsolve as ng
from netgen.csg import CSGeometry,OrthoBrick,Pnt
import profile_integrator as profile

ng.SetNumThreads(1)
geo=CSGeometry()
geo.Add(OrthoBrick(Pnt(0,0,0),Pnt(.5,1,1)).mat('left'))
geo.Add(OrthoBrick(Pnt(.5,0,0),Pnt(1,1,1)).mat('right'))
mesh=ng.Mesh(geo.GenerateMesh(maxh=.4))
fes=ng.H1(mesh,order=2,dirichlet='.*')
u,v=fes.TnT();g=ng.grad(u)
stock=ng.BilinearForm(fes,symmetric=True)
stock+=((1+ng.x)*g*ng.grad(v)).Compile()*ng.dx(definedon=mesh.Materials('left'),bonus_intorder=2)
stock+=((.2+ng.sqrt(g*g+.01))*g*ng.grad(v)).Compile()*ng.dx(definedon=mesh.Materials('right'),bonus_intorder=2)
wrapped=ng.BilinearForm(fes,symmetric=True)
for bfi in profile.wrap_integrators(stock):wrapped+=bfi
phi=ng.GridFunction(fes);phi.Set(ng.x**2+ng.y*ng.z)
records=[]
for repeat in range(3):
    profile.reset()
    with ng.TaskManager():
        ts=time.time_ns();stock.AssembleLinearization(phi.vec);stock_s=(time.time_ns()-ts)*1e-9
        ts=time.time_ns();wrapped.AssembleLinearization(phi.vec);wrapped_s=(time.time_ns()-ts)*1e-9
    a=stock.mat.AsVector().FV().NumPy();b=wrapped.mat.AsVector().FV().NumPy()
    error=float(np.linalg.norm(a-b)/np.linalg.norm(a))
    assert error<1e-14
    stats=profile.snapshot()
    calls=sum(row['linearized_calls'] for row in stats['integrators'])
    assert len(stats['integrators'])==2 and calls==mesh.ne
    records.append(dict(repeat=repeat,stock_s=stock_s,wrapped_s=wrapped_s,relative_matrix_error=error,profile=stats))
out=dict(complete=True,threads=1,BLAS_threads=1,elements=mesh.ne,DOF=fes.ndof,records=records)
(Path(__file__).resolve().parents[1]/'results/integrator_smoke.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
