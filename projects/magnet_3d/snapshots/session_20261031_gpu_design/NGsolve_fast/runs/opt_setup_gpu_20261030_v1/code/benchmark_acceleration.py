"""Sequential, fixed-input validation and timing of each setup backend."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
import argparse
import gc
import hashlib
import json
import traceback
from pathlib import Path
import numpy as np
import ngsolve as ng
from accelerated_solver import ROOT, PROJECT, Events, LinearBackend, solve
from forward3d import dump, form, field, rings
from material_inverse import InverseSteel
from setup_runtime import TangentSetup, CHOICES


SOURCE=PROJECT/'runs/opt_e2e_gpu_v2_20261029T1900Z'
CASES={
    'initial':SOURCE/'baseline',
    'difficult':SOURCE/'evaluations/eval_0008_98cce1b016cf0880_linesearch',
    'final':SOURCE/'evaluations/eval_0032_63e363b8995641e7_linesearch',
}


def load_saved(case, order):
    source=CASES[case]
    paths=[source/'config/case3d.json',source/'results/field/mesh.vol',source/'results/field/potential.sol']
    hashes={str(p.relative_to(PROJECT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    cfg=json.loads(paths[0].read_text());mesh=ng.Mesh(str(paths[1]))
    fes=ng.H1(mesh,order=order,dirichlet='outer')
    saved=None
    if order==4:
        saved=ng.GridFunction(fes);saved.Load(str(paths[2]))
    return source,cfg,mesh,fes,saved,hashes


def tangent(args,ev,cfg,mesh,fes,saved):
    assert saved is not None,'Saved-state tangent comparisons require p4'
    marker=ev.markers;free=np.asarray(fes.FreeDofs(),bool)
    vector=saved.vec.CreateVector()
    vector.FV().NumPy()[:]=np.random.default_rng(20261030).normal(size=fes.ndof)
    vector.FV().NumPy()[~free]=0
    reference=None
    if args.comparison:
        refdir=ROOT/'results'/args.comparison
        previous=json.loads((refdir/'benchmark.json').read_text())
        assert previous['complete'] and previous['case']==args.case
        assert previous['setup_backend']=='stock' and previous['DOF']==fes.ndof
        reference=np.load(refdir/'actions.npz')
    inv=InverseSteel()
    with marker.phase('tangent_sequence_including_validation'):
        with marker.phase('setup_preparation'):
            setup=TangentSetup(mesh,fes,cfg,inv,kind=args.setup_backend,markers=marker)
        phi=saved.vec.CreateVector();rows=[];arrays={}
        for step,scale in enumerate((0.,.7,1.,1.)):
            phi.data=scale*saved.vec
            ev.emit('tangent',step=step,field_scale=scale,setup_backend=args.setup_backend)
            mat,pre=setup.assemble(phi,True)
            # Device conversion is part of the implementation cost, validation is not.
            with marker.phase('device_update'):
                linear=LinearBackend(args.linear_backend)
                linear.update(mat,pre,True,device_mat=setup.device_matrix)
            with marker.phase('validation_actions'):
                av=vector.CreateVector();av.data=mat*vector
                pv=vector.CreateVector();pv.data=pre*vector
                dav=linear.da.CreateRowVector();dv=linear.da.CreateColVector();dv.data=vector
                dav.data=linear.da*dv;applied=vector.CreateVector();applied.data=dav
                dpv=linear.dp.CreateRowVector();dpv.data=linear.dp*dv
                device_pre=vector.CreateVector();device_pre.data=dpv
                current={'matrix':av.FV().NumPy().copy(),'preconditioner':pv.FV().NumPy().copy()}
                device_errors={
                    'matrix':float(np.linalg.norm(applied.FV().NumPy()-current['matrix'])/np.linalg.norm(current['matrix'])),
                    'preconditioner':float(np.linalg.norm(device_pre.FV().NumPy()-current['preconditioner'])/np.linalg.norm(current['preconditioner']))}
                assert device_errors['matrix']<1e-12 and device_errors['preconditioner']<1e-10,device_errors
                errors={}
                for key,value in current.items():
                    name=f'{step}_{key}';arrays[name]=value
                    if reference is not None:
                        errors[key]=float(np.linalg.norm(value-reference[name])/np.linalg.norm(reference[name]))
                if errors:
                    assert errors['matrix']<1e-12 and errors['preconditioner']<1e-10,errors
            rows.append(dict(step=step,field_scale=scale,device_errors=device_errors,
                             errors_vs_stock=errors,setup=setup.info()))
            dump(ev.folder/'partial.json',dict(rows=rows))
            del linear,dav,dv,dpv;gc.collect()
    np.savez(ev.folder/'actions.npz',**arrays)
    if reference is not None:reference.close()
    return dict(rows=rows,setup=setup.info(),scope='One mesh preparation plus four tangent/BDDC refreshes at scales 0,.7,1,1; validation action intervals are explicitly separate')


def cold(args,ev,cfg,mesh,fes,saved):
    with ev.markers.phase('cold_solve_total'):
        phi,result=solve(mesh,fes,cfg,backend=args.linear_backend,events=ev,setup_backend=args.setup_backend)
    comparison={}
    if saved is not None:
        other=saved
        if args.comparison:
            other=ng.GridFunction(fes);other.Load(str(ROOT/'results'/args.comparison/'potential.sol'))
        free=np.asarray(fes.FreeDofs(),bool)
        diff=phi.vec.FV().NumPy()[free]-other.vec.FV().NumPy()[free]
        relative=float(np.linalg.norm(diff)/np.linalg.norm(other.vec.FV().NumPy()[free]))
        points,_=rings(z=cfg['ROI']['center_mm'][1]);xyz=points*.001
        mapped=mesh(xyz[:,0],xyz[:,1],xyz[:,2]);inv=InverseSteel()
        a=np.asarray(field(mesh,phi,cfg,inv)(mapped));b=np.asarray(field(mesh,other,cfg,inv)(mapped))
        error=float(np.max(np.abs(a-b)))
        assert relative<1e-9 and error<1e-10,(relative,error)
        comparison=dict(potential_relative_error=relative,ROI_component_max_error_T=error)
    return dict(result=result,comparison=comparison,scope='Cold nonlinear solve, including setup preprocessing, transfers, original nonlinear residuals/line search, true linear residuals, ROI and saving')


def adjoint(args,ev,source,cfg,mesh,fes,saved):
    from adjoint_runtime import gradient
    assert saved is not None
    with np.load(source/'results/field/ROI.npz') as archive:
        samples={key:archive[key] for key in archive.files}
    with ev.markers.phase('adjoint_total'):
        result=gradient(mesh,fes,cfg,saved,backend=args.linear_backend,emit=ev.emit,
                        mapped_points=samples,setup_backend=args.setup_backend,markers=ev.markers)
    comparison={}
    if args.comparison:
        other=json.loads((ROOT/'results'/args.comparison/'benchmark.json').read_text())['result']
        for key,value in result['gradients_per_radian'].items():
            a=np.asarray(value);b=np.asarray(other['gradients_per_radian'][key])
            relative=float(np.linalg.norm(a-b)/max(np.linalg.norm(b),1e-30))
            assert relative<1e-8,(key,relative)
            comparison[key]=relative
    return dict(result=result,gradient_relative_errors=comparison,scope='Two-RHS adjoint with original observation and shape derivatives; only tangent/BDDC preparation implementation changes')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--case',choices=CASES,required=True)
    parser.add_argument('--mode',choices=('tangent','cold','adjoint'),required=True)
    parser.add_argument('--setup-backend',choices=CHOICES,required=True)
    parser.add_argument('--linear-backend',choices=('cpu','gpu'),default='gpu')
    parser.add_argument('--threads',type=int,default=8)
    parser.add_argument('--order',type=int,default=4)
    parser.add_argument('--label',required=True)
    parser.add_argument('--comparison')
    args=parser.parse_args();ng.SetNumThreads(args.threads)
    ev=Events(ROOT/'results'/args.label)
    try:
        with ev.markers.phase('load_saved_mesh'):
            source,cfg,mesh,fes,saved,hashes=load_saved(args.case,args.order)
        if args.comparison:
            comparison=json.loads((ROOT/'results'/args.comparison/'benchmark.json').read_text())
            assert comparison['complete'] and comparison['case']==args.case
            assert comparison['mode']==args.mode and comparison['order']==args.order
            assert comparison['source_SHA256']==hashes
        with ng.TaskManager():
            if args.mode=='tangent':result=tangent(args,ev,cfg,mesh,fes,saved)
            elif args.mode=='cold':result=cold(args,ev,cfg,mesh,fes,saved)
            else:result=adjoint(args,ev,source,cfg,mesh,fes,saved)
        result.update(complete=True,case=args.case,mode=args.mode,setup_backend=args.setup_backend,
                      linear_backend=args.linear_backend,threads=args.threads,BLAS_threads=1,
                      DOF=fes.ndof,order=args.order,source_SHA256=hashes)
        result['driver_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        dump(ev.folder/'benchmark.json',result)
        ev.emit('benchmark_complete',label=args.label)
    except BaseException:
        dump(ev.folder/'failure.json',dict(error=traceback.format_exc()));raise
    finally:ev.close()


if __name__=='__main__':main()
