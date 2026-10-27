"""Small OCC/NGSolve/BDDC/CG test, independent of the full magnet experiment."""
import json,os,sys,time
from pathlib import Path
import numpy as np
import ngsolve as ng
import netgen
from netgen.occ import Box,Pnt,OCCGeometry
from ngsolve.krylovspace import CGSolver
from threadpoolctl import threadpool_info
base=Path(__file__).resolve().parent
assert ng.__version__=='6.2.2608'
rows=[]
shape=Box(Pnt(0,0,0),Pnt(1,1,1));shape.faces.name='wall'
ng.SetNumThreads(1);mesh=ng.Mesh(OCCGeometry(shape).GenerateMesh(maxh=.4))
for threads in [1,2]:
    ng.SetNumThreads(threads);start=time.perf_counter()
    with ng.TaskManager():
        fes=ng.H1(mesh,order=2,dirichlet='wall');u,v=fes.TnT()
        a=ng.BilinearForm(fes);a+=ng.grad(u)*ng.grad(v)*ng.dx
        pre=ng.Preconditioner(a,'bddc');a.Assemble()
        f=ng.LinearForm(fes);f+=6*v*ng.dx;f.Assemble()
        g=ng.GridFunction(fes);exact=ng.x*(1-ng.x)+ng.y*(1-ng.y)+ng.z*(1-ng.z)
        g.Set(exact,definedon=mesh.Boundaries('wall'))
        rhs=f.vec.CreateVector();rhs.data=f.vec-a.mat*g.vec
        cg=CGSolver(a.mat,pre=pre.mat,tol=1e-12,maxiter=200,printrates=False)
        g.vec.data+=cg.Solve(rhs)
        error=float(ng.sqrt(ng.Integrate((g-exact)**2,mesh)))
        assert error<1e-9
        rows.append({'threads':threads,'DOF':fes.ndof,'CG_iterations':cg.iterations,'L2_error':error,'seconds':time.perf_counter()-start})
result={'passed':True,'NGSolve':ng.__version__,'Netgen':netgen.__version__,'Python':sys.version,'tests':rows,
        'BLAS_threads':threadpool_info(),'runtime_env':{k:os.environ.get(k) for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']}}
(base/'results/headless_test.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result),flush=True)
