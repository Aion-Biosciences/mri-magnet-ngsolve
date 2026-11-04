"""Small one-thread cold/warm nonlinear checks of accepted-residual reuse."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
import json
from pathlib import Path
import numpy as np
import ngsolve as ng
from netgen.csg import CSGeometry,OrthoBrick,Pnt
from accelerated_solver import solve
from forward3d import form
from material_inverse import InverseSteel


def main():
    root=Path(__file__).resolve().parents[1]
    output=root/'results/residual_reuse_smoke.json'
    if output.exists():raise FileExistsError(output)
    ng.SetNumThreads(1)
    geo=CSGeometry()
    box=OrthoBrick(Pnt(-.05,-.04,0),Pnt(.05,.04,.08)).bc('outer')
    magnet=OrthoBrick(Pnt(-.03,-.01,.025),Pnt(-.02,.01,.045)).bc('interface')
    steel=OrthoBrick(Pnt(.02,-.015,.02),Pnt(.03,.015,.05)).bc('interface')
    geo.Add((box-magnet-steel).mat('air'));geo.Add(magnet.mat('magnet'));geo.Add(steel.mat('steel'))
    mesh=ng.Mesh(geo.GenerateMesh(maxh=.02));fes=ng.H1(mesh,order=2,dirichlet='outer')
    cfg=dict(magnets={'magnet':{'Br_xyz_T':[0.,0.,1.2]}},mur=1.05,ROI={'center_mm':[0.,35.]})
    free=np.asarray(fes.FreeDofs(),bool);records=[];initial=None
    with ng.TaskManager():
        for label in ('cold','warm'):
            left,base=solve(mesh,fes,cfg,backend='cpu',setup_backend='stock',save=False,
                            initial=initial,reuse_residual=False)
            context={}
            right,new=solve(mesh,fes,cfg,backend='cpu',setup_backend='stock',save=False,
                            initial=initial,reuse_residual=True,context_out=context)
            rel=float(ng.Norm(left.vec-right.vec)/ng.Norm(left.vec))
            assert rel<1e-12,(label,rel)
            assert base['Newton_updates']==new['Newton_updates']
            assert base['CG_iterations']==new['CG_iterations']
            assert [h['alpha'] for h in base['history']]==[h['alpha'] for h in new['history']]
            assert max(abs(base['metrics'][k]-new['metrics'][k]) for k in ('J','mean_mT'))<1e-12
            assert context['converged'] and context['phi'] is right
            a=form(mesh,fes,cfg,InverseSteel());r=right.vec.CreateVector();z=right.vec.CreateVector();z[:]=0
            a.Apply(z,r);norm=np.linalg.norm(r.FV().NumPy()[free])
            a.Apply(right.vec,r);actual=float(np.linalg.norm(r.FV().NumPy()[free])/norm)
            assert actual<1e-12
            oldcounts=base['residual_reuse'];newcounts=new['residual_reuse']
            assert newcounts['iteration_evaluations']==(0 if label=='cold' else 1)
            assert oldcounts['iteration_evaluations']==base['Newton_updates']+1
            records.append(dict(case=label,relative_solution_error=rel,actual_nonlinear_residual=actual,
                                Newton_updates=new['Newton_updates'],CG_iterations=new['CG_iterations'],
                                original_counts=oldcounts,reuse_counts=newcounts))
            initial=right.vec.CreateVector();initial.data=.7*right.vec
    output.write_text(json.dumps(dict(complete=True,threads=1,BLAS_threads=1,DOF=fes.ndof,
        scope='Tiny synthetic air/magnet/nonlinear-steel model; production physics/config unchanged',records=records),indent=2)+'\n')
    print(output,flush=True)
    print(json.dumps(records),flush=True)


if __name__=='__main__':main()
