"""Tiny changing-coefficient CPU/cuDSS action and CG regression (one thread)."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import json,time,argparse
from pathlib import Path
import numpy as np
import ngsolve as ng
import ngsolve.gpu
from netgen.occ import unit_cube
from ngsolve.krylovspace import CGSolver
import gpu_coarse
ap=argparse.ArgumentParser();ap.add_argument('--label',required=True);ap.add_argument('--cached',action='store_true');args=ap.parse_args()
ng.SetNumThreads(1)
gpu_coarse.load();gpu_coarse.reset_stats()
if args.cached:
    import cache_bddc
    cache_bddc.load()
out=Path(__file__).resolve().parents[1]/'results'/args.label
out.mkdir(exist_ok=False)
mesh=ng.Mesh(unit_cube.GenerateMesh(maxh=.6))
fes=ng.H1(mesh,order=3,dirichlet='.*');u,v=fes.TnT();p=ng.Parameter(0.)
a=ng.BilinearForm(fes,symmetric=True);a+=(1+p*ng.x)*ng.InnerProduct(ng.grad(u),ng.grad(v))*ng.dx
stock=ng.Preconditioner(a,'bddc');gpu=ng.Preconditioner(a,'cache_bddc' if args.cached else 'bddc',inverse='cudss')
vector=ng.GridFunction(fes).vec;free=np.asarray(fes.FreeDofs(),bool)
vector.FV().NumPy()[:]=np.random.default_rng(1234).normal(size=fes.ndof);vector.FV().NumPy()[~free]=0
records=[];previous=None
for value in (0.,.2,.9):
    p.Set(value)
    with ng.TaskManager():
        a.Assemble();ref=vector.CreateVector();ref.data=stock.mat*vector
        got=vector.CreateVector();got.data=gpu.mat*vector
        dp=gpu.mat.CreateDeviceMatrix();dv=dp.CreateColVector();dv.data=vector
        dd=dp.CreateRowVector();dd.data=dp*dv;host=vector.CreateVector();host.data=dd
        err_host=float(np.linalg.norm(got.FV().NumPy()-ref.FV().NumPy())/np.linalg.norm(ref.FV().NumPy()))
        err_device=float(np.linalg.norm(host.FV().NumPy()-ref.FV().NumPy())/np.linalg.norm(ref.FV().NumPy()))
        assert max(err_host,err_device)<1e-11,(err_host,err_device)
        da=a.mat.CreateDeviceMatrix();cg=CGSolver(da,pre=dp,tol=1e-13,maxiter=200)
        sol=cg.Solve(dv);xs=vector.CreateVector();xs.data=sol
        res=vector.CreateVector();res.data=a.mat*xs-vector
        residual=float(np.linalg.norm(res.FV().NumPy()[free])/np.linalg.norm(vector.FV().NumPy()[free]))
        assert residual<1e-12,residual
        change=None if previous is None else float(np.linalg.norm(got.FV().NumPy()-previous))
        if change is not None:assert change>1e-4,change
        previous=got.FV().NumPy().copy()
    row=dict(coefficient=value,host_preconditioner_relative_error=err_host,device_preconditioner_relative_error=err_device,
             CG_iterations=cg.iterations,true_residual=residual,action_change=change,stats=gpu_coarse.stats())
    records.append(row);print(json.dumps(row),flush=True)
s=gpu_coarse.stats()
if args.cached:assert s['analysis_calls']==1 and s['factor_calls']==3 and s['refactor_calls']==2,s
else:assert s['analysis_calls']==3 and s['factor_calls']==3,s
result=dict(complete=True,DOF=fes.ndof,elements=mesh.ne,threads=1,BLAS_threads=1,records=records,
            semantics='Original SPD matrix and BDDC; FP64 no downcast, no hybrid CPU numeric execution, no pivot perturbation')
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
