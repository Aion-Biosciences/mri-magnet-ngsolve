import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
from pathlib import Path
import argparse,json,time
import numpy as np
import ngsolve as ng
from netgen.csg import CSGeometry,OrthoBrick,Pnt
from forward3d import form
from material_inverse import InverseSteel
from gpu_assembly import GpuElementAssembler

parser=argparse.ArgumentParser();parser.add_argument('--order',type=int,default=4)
parser.add_argument('--threads',type=int,default=1);parser.add_argument('--cudss',action='store_true');args=parser.parse_args()
ng.SetNumThreads(args.threads)
if args.cudss:
    import cache_bddc,gpu_coarse
    cache_bddc.load();gpu_coarse.load()
def preconditioner(a):
    return ng.Preconditioner(a,'cache_bddc',inverse='cudss') if args.cudss else ng.Preconditioner(a,'bddc')
root=Path(__file__).resolve().parents[1]
geo=CSGeometry()
geo.Add(OrthoBrick(Pnt(0,0,0),Pnt(.33,1,1)).mat('air'))
geo.Add(OrthoBrick(Pnt(.33,0,0),Pnt(.66,1,1)).mat('magnet'))
geo.Add(OrthoBrick(Pnt(.66,0,0),Pnt(1,1,1)).mat('steel'))
mesh=ng.Mesh(geo.GenerateMesh(maxh=.7));fes=ng.H1(mesh,order=args.order,dirichlet='.*')
cfg={'magnets':{'magnet':{'Br_xyz_T':[0.,0.,1.2]}},'mur':1.05};inverse=InverseSteel();phi=ng.GridFunction(fes)
print('Preparing GPU assembler',flush=True)
assembler=GpuElementAssembler(fes,cfg,inverse)
print('Prepared '+json.dumps(assembler.metadata),flush=True)
stock=form(mesh,fes,cfg,inverse);pre_stock=ng.Preconditioner(stock,'bddc')
wrapped=ng.BilinearForm(fes,symmetric=True);wrapped+=assembler.bfi
pre_wrapped=preconditioner(wrapped)
direct=ng.BilinearForm(fes,symmetric=True);direct+=assembler.bfi
with ng.TaskManager():direct.Assemble()
pre_direct=preconditioner(direct)
records=[];v=phi.vec.CreateVector();v.FV().NumPy()[:]=np.random.default_rng(123).normal(size=fes.ndof)
for repeat,scale in enumerate([0.,100.,10000.,1e6]):
    phi.Set(scale*(ng.x**2+ng.y*ng.z+.2*ng.z**4))
    with ng.TaskManager():stock.AssembleLinearization(phi.vec)
    print('stock assembled '+str(scale),flush=True)
    mats,timing=assembler.element_matrices(phi.vec);assembler.bfi.set_matrices(mats)
    with ng.TaskManager():wrapped.AssembleLinearization(phi.vec)
    ref=stock.mat.AsVector().FV().NumPy().copy();out=wrapped.mat.AsVector().FV().NumPy()
    relative=float(np.linalg.norm(ref-out)/np.linalg.norm(ref))
    av=(stock.mat*v).Evaluate();aw=(wrapped.mat*v).Evaluate()
    action=float(ng.Norm(av-aw)/ng.Norm(av))
    ps=(pre_stock.mat*v).Evaluate();pw=(pre_wrapped.mat*v).Evaluate()
    pe=float(ng.Norm(ps-pw)/ng.Norm(ps))
    print('before scatter errors '+json.dumps([relative,action,pe]),flush=True)
    scatter_timing=assembler.scatter_to_host_matrix(direct.mat)
    scattered=float(np.linalg.norm(ref-direct.mat.AsVector().FV().NumPy())/np.linalg.norm(ref))
    with ng.TaskManager():assembler.build_preconditioner(pre_direct,direct.mat,mats)
    pw2=(pre_direct.mat*v).Evaluate();direct_pre=float(ng.Norm(ps-pw2)/ng.Norm(ps))
    record=dict(scale=scale,matrix_relative_error=relative,action_relative_error=action,preconditioner_relative_error=pe,
                gpu_scatter_matrix_relative_error=scattered,direct_preconditioner_relative_error=direct_pre,**timing,**scatter_timing)
    records.append(record);print(json.dumps(record),flush=True)
    assert max(relative,action,scattered)<1e-12,record
    assert max(pe,direct_pre)<1e-10,record
out=dict(complete=True,threads=args.threads,BLAS_threads=1,cudss=args.cudss,DOF=fes.ndof,metadata=assembler.metadata,records=records)
suffix=f'_t{args.threads}'+('_cudss' if args.cudss else '')
(root/f'results/gpu_assembly_smoke_p{args.order}{suffix}.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out,indent=2))
