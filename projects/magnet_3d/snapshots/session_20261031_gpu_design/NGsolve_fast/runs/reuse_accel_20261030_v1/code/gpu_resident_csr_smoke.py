"""Native live-CSR action/CG, mutation and lifetime regressions on one thread."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
import argparse,gc,json
from pathlib import Path
import numpy as np
import ngsolve as ng
import ngsolve.gpu as gpu
from ngsolve.krylovspace import CGSolver
from netgen.csg import CSGeometry,OrthoBrick,Pnt
from forward3d import form
from material_inverse import InverseSteel
from setup_runtime import TangentSetup
import gpu_resident_csr

ng.SetNumThreads(1)
parser=argparse.ArgumentParser();parser.add_argument('--order',type=int,default=4);parser.add_argument('--label',default='');args=parser.parse_args()
root=Path(__file__).resolve().parents[1]
out=root/'results'/f'resident_csr_smoke_p{args.order}{args.label}'
out.mkdir(exist_ok=False)
geo=CSGeometry()
geo.Add(OrthoBrick(Pnt(0,0,0),Pnt(.33,1,1)).mat('air'))
geo.Add(OrthoBrick(Pnt(.33,0,0),Pnt(.66,1,1)).mat('magnet'))
geo.Add(OrthoBrick(Pnt(.66,0,0),Pnt(1,1,1)).mat('steel'))
mesh=ng.Mesh(geo.GenerateMesh(maxh=.7));fes=ng.H1(mesh,order=args.order,dirichlet='.*')
cfg={'magnets':{'magnet':{'Br_xyz_T':[0.,0.,1.2]}},'mur':1.05};inverse=InverseSteel();phi=ng.GridFunction(fes)
with ng.TaskManager():setup=TangentSetup(mesh,fes,cfg,inverse,'gpu-assembly',resident_matrix=True)
stock=form(mesh,fes,cfg,inverse)
free=np.asarray(fes.FreeDofs(),bool)
v=phi.vec.CreateVector();v.FV().NumPy()[:]=np.random.default_rng(123).normal(size=fes.ndof);v.FV().NumPy()[~free]=0.
records=[];first_pointer=None;first_operator=None
for iteration,scale in enumerate([0.,100.,10000.,1e6]):
    phi.Set(scale*(ng.x**2+ng.y*ng.z+.2*ng.z**4))
    with ng.TaskManager():
        stock.AssembleLinearization(phi.vec)
        hostmat,pre=setup.assemble(phi.vec,True)
        resident=setup.device_matrix;stat=resident.stats()
        if first_pointer is None:first_pointer=stat['live_device_pointer'];first_operator=resident
        assert resident is first_operator and stat['live_device_pointer']==first_pointer
        assert stat['generation']==iteration+1 and stat['csr_values_reupload_bytes']==0
        legacy=hostmat.CreateDeviceMatrix()
        x=resident.CreateColVector();x.data=v
        y=resident.CreateRowVector();y.data=resident*x
        yl=legacy.CreateRowVector();yl.data=legacy*x
        host=v.CreateVector();host.data=y;old=v.CreateVector();old.data=yl
        reference=(stock.mat*v).Evaluate()
        action=float(ng.Norm(host-reference)/ng.Norm(reference))
        legacy_error=float(ng.Norm(host-old)/ng.Norm(old))
        yt=resident.CreateRowVector();yt.data=resident.T*x
        ht=v.CreateVector();ht.data=yt
        trans=float(ng.Norm(ht-reference)/ng.Norm(reference))
        dp=pre.CreateDeviceMatrix();cg=CGSolver(resident,pre=dp,tol=1e-15,maxiter=900)
        sol=cg.Solve(x);hs=v.CreateVector();hs.data=sol
        residual=(stock.mat*hs-v).Evaluate()
        rel=float(np.linalg.norm(residual.FV().NumPy()[free])/np.linalg.norm(v.FV().NumPy()[free]))
    row=dict(scale=scale,action_error=action,legacy_gpu_action_error=legacy_error,
             transpose_action_error=trans,CG_iterations=cg.iterations,independent_CPU_true_residual=rel,
             resident=resident.stats())
    records.append(row);print(json.dumps(row),flush=True)
    assert max(action,legacy_error,trans)<1e-12,row
    assert rel<1e-12,row

# Reject stale generations and changed pointers without modifying valid state.
stale_rejected=False;pointer_rejected=False;stat=resident.stats()
try:resident.updated(stat['generation'],first_pointer)
except Exception:stale_rejected=True
try:resident.updated(stat['generation']+1,first_pointer+8)
except Exception:pointer_rejected=True
assert stale_rejected and pointer_rejected
info=setup.info()
del setup;gc.collect()
y.data=resident*x
retained=v.CreateVector();retained.data=y
lifetime_error=float(ng.Norm(retained-reference)/ng.Norm(reference));assert lifetime_error<1e-12

# Explicit symmetric lower-storage CSR exercises the native symmetric branch.
sym=gpu_resident_csr._symmetric_fixture()
symdev=gpu_resident_csr.from_host_graph(sym)
symdev.updated(1,symdev.values_pointer)
sv=sym.CreateColVector();sv.FV().NumPy()[:]=np.linspace(.1,1.,5)
sx=symdev.CreateColVector();sx.data=sv;sy=symdev.CreateRowVector();sy.data=symdev*sx
sh=sv.CreateVector();sh.data=sy;sref=(sym*sv).Evaluate()
symerror=float(ng.Norm(sh-sref)/ng.Norm(sref));assert symerror<1e-13
assert symdev.stats()['symmetric_storage']
del sym;gc.collect();sy.data=symdev*sx;sh.data=sy
symlifetime=float(ng.Norm(sh-sref)/ng.Norm(sref));assert symlifetime<1e-13

result=dict(complete=True,threads=1,BLAS_threads=1,order=args.order,DOF=fes.ndof,
            records=records,stale_generation_rejected=stale_rejected,changed_pointer_rejected=pointer_rejected,
            owner_lifetime_action_error=lifetime_error,symmetric_storage_action_error=symerror,
            symmetric_owner_lifetime_action_error=symlifetime,setup=info)
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'complete':True,'path':str(out/'result.json')}),flush=True)
