"""Tiny one-thread assembly/preconditioner check, called by the two-process test."""
from pathlib import Path
import ctypes,json,os,sys,time
import numpy as np
import ngsolve as ng
from netgen.csg import unit_cube

p=Path(__file__).resolve().parent
out=p.parent/'results'
mode=sys.argv[1]
ng.SetNumThreads(1)
if mode=='baseline':
    netmesh=unit_cube.GenerateMesh(maxh=.45)
    netmesh.Save(str(out/'cholesky_smoke_mesh.vol.gz'))
# Both processes reload the same serialized geometry; retaining the generated
# in-memory mesh in only one process introduces serialization-level roundoff.
mesh=ng.Mesh(str(out/'cholesky_smoke_mesh.vol.gz'))
fes=ng.H1(mesh,order=2,dirichlet='.*')
u,v=fes.TnT()
phi=ng.GridFunction(fes)
phi.Set(ng.x**2+ng.y*ng.z)
a=ng.BilinearForm(fes,symmetric=True)
a+=((.2+ng.sqrt(ng.InnerProduct(ng.grad(u),ng.grad(u))+.01))*ng.InnerProduct(ng.grad(u),ng.grad(v))).Compile()*ng.dx(bonus_intorder=2)
pre=ng.Preconditioner(a,'bddc')
lib=None
if mode=='preload':
    lib=ctypes.CDLL(str(p/'libprofile_cholesky.so'))
    lib.profile_cholesky_json.restype=ctypes.c_char_p
    lib.profile_cholesky_set_enabled.argtypes=[ctypes.c_int]
    lib.profile_cholesky_reset()
records=[]
for repeat in range(3):
    if lib: lib.profile_cholesky_reset()
    os.environ['PROFILE_CHOLESKY_MARKER_PREFIX']=str(out/f'cholesky_smoke_phase_{repeat}')
    start=time.time_ns()
    with ng.TaskManager(): a.AssembleLinearization(phi.vec)
    elapsed=(time.time_ns()-start)*1e-9
    rhs=phi.vec.CreateVector()
    rhs.FV().NumPy()[:]=np.sin(np.arange(fes.ndof)*.17)
    applied=phi.vec.CreateVector()
    pre.mat.Mult(rhs,applied)
    np.savez(out/f'cholesky_smoke_{mode}_{repeat}.npz',matrix=a.mat.AsVector().FV().NumPy(),pre_applied=applied.FV().NumPy())
    records.append({'repeat':repeat,'assembly_wall_s':elapsed,'profile':json.loads(lib.profile_cholesky_json()) if lib else None})
result={'mode':mode,'NGSolve_threads':1,'BLAS_threads':1,'elements':mesh.ne,'DOF':fes.ndof,'records':records}
(out/f'cholesky_smoke_{mode}.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result),flush=True)
