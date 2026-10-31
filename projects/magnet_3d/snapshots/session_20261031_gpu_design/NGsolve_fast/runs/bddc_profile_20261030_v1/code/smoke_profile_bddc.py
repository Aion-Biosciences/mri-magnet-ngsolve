"""One-thread tiny-mesh assembly/application equality check; no field solve."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
from pathlib import Path
import ctypes,json,time
import numpy as np
import ngsolve as ng
from netgen.csg import unit_cube

p=Path(__file__).resolve().parent
lib=ctypes.CDLL(str(p/'libprofile_bddc.so'),mode=ctypes.RTLD_GLOBAL)
lib.profile_bddc_json.restype=ctypes.c_char_p
lib.profile_bddc_enable.argtypes=[ctypes.c_int]
ng.SetNumThreads(1)
with ng.TaskManager():
    mesh=ng.Mesh(unit_cube.GenerateMesh(maxh=.4))
    fes=ng.H1(mesh,order=4,dirichlet='.*');u,v=fes.TnT()
    phi=ng.GridFunction(fes)
    outputs={};timing={}
    for label,on in [('bddc',0),('profile_bddc_disabled',0),('profile_bddc_enabled',1)]:
        form=ng.BilinearForm(fes,symmetric=True);form+=(ng.grad(u)*ng.grad(v)+u*v)*ng.dx
        pre=ng.Preconditioner(form,'bddc' if label=='bddc' else 'profile_bddc')
        lib.profile_bddc_enable(on);lib.profile_bddc_reset()
        t=time.time_ns();form.AssembleLinearization(phi.vec);wall=(time.time_ns()-t)/1e9
        timing[label]=dict(wall_seconds=wall,profile=json.loads(lib.profile_bddc_json()))
        x=phi.vec.CreateVector();x.FV().NumPy()[:]=np.random.default_rng(13).normal(size=fes.ndof)
        x.FV().NumPy()[~np.asarray(fes.FreeDofs(),bool)]=0
        mx=x.CreateVector();px=x.CreateVector();mx.data=form.mat*x;px.data=pre.mat*x
        outputs[label]=dict(matrix=mx.FV().NumPy().copy(),preconditioner=px.FV().NumPy().copy())
    errors={}
    for label in ('profile_bddc_disabled','profile_bddc_enabled'):
        errors[label]={k:float(np.linalg.norm(outputs[label][k]-outputs['bddc'][k])/np.linalg.norm(outputs['bddc'][k]))
                       for k in ('matrix','preconditioner')}
        assert errors[label]['matrix']<1e-12 and errors[label]['preconditioner']<1e-10
result=dict(complete=True,threads=1,BLAS_threads=1,new_field_solves=0,DOF=fes.ndof,relative_errors=errors,timing=timing)
(p.parent/'validation/profile_bddc_smoke.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
