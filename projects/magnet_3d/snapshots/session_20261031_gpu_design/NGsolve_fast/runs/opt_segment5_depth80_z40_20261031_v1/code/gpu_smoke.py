import os, json, time
from pathlib import Path
import numpy as np
import ngsolve as ng
from ngsolve.krylovspace import CGSolver
import ngsolve.gpu as gpu
ng.SetNumThreads(1)
assert gpu.backend == 'cuda', 'Refuse CPU fallback'
assert gpu.GetGPUDevice().has_float64
with ng.TaskManager():
    mesh=ng.Mesh(ng.unit_cube.GenerateMesh(maxh=.3))
    fes=ng.H1(mesh,order=3,dirichlet='.*')
    u,v=fes.TnT()
    a=ng.BilinearForm(fes,symmetric=True)
    a+=ng.grad(u)*ng.grad(v)*ng.dx
    pre=ng.Preconditioner(a,'bddc')
    a.Assemble()
    f=ng.LinearForm(fes); f+=v*ng.dx; f.Assemble()
    cpu=CGSolver(a.mat,pre=pre.mat,tol=1e-12,maxiter=900).Solve(f.vec)
    t=time.perf_counter(); da=a.mat.CreateDeviceMatrix(); dp=pre.mat.CreateDeviceMatrix()
    db=da.CreateColVector(); db.data=f.vec
    print(da.GetOperatorInfo(),dp.GetOperatorInfo(),flush=True)
    cg=CGSolver(da,pre=dp,tol=1e-12,maxiter=900)
    dx=cg.Solve(db)
    host=f.vec.CreateVector();host.data=dx
    result=dict(backend=gpu.backend,device=gpu.GetGPUDevice().name,ndof=fes.ndof,
                relative_difference=ng.Norm(host-cpu)/ng.Norm(cpu),iterations=cg.iterations,
                conversion_and_solve_s=time.perf_counter()-t,
                matrix=str(da.GetOperatorInfo()),preconditioner=str(dp.GetOperatorInfo()))
    assert result['relative_difference']<1e-10
print(json.dumps(result,indent=2),flush=True)
(Path(__file__).resolve().parents[1]/'validation/gpu_smoke.json').write_text(json.dumps(result,indent=2)+'\n')
