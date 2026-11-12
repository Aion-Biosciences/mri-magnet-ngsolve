"""FP64 CG/BDDC application backend; unchanged D05 residual and tolerances."""
import os
for _k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[_k]='1'
import argparse, collections, contextlib, hashlib, json, time, traceback, threading
from pathlib import Path
import numpy as np
import psutil
import ngsolve as ng
from ngsolve.krylovspace import CGSolver
from forward3d import form, field, evaluate, rings, dump, utc
from material_inverse import InverseSteel
from roi_objective import analyze, roi_points
from phase_markers import PhaseMarkers, NoMarkers
from setup_runtime import TangentSetup, CHOICES as SETUP_CHOICES

ROOT=Path(__file__).resolve().parents[1]
PROJECT=ROOT.parents[1]

def timer_snapshot():
    return {r['name']:dict(r) for r in ng.Timers()}

def timer_delta(before,after):
    out={}
    for k,v in after.items():
        if any(s in k.lower() for s in ('bddc','cholesky','assemble','factor')):
            out[k]={n:v[n]-before.get(k,{}).get(n,0) for n in ('time','counts')}
    return out

class Events:
    def __init__(self,folder):
        self.folder=Path(folder).resolve()
        if not self.folder.is_relative_to((ROOT/'results').resolve()):
            raise ValueError('Numerical outputs must stay inside this prepared run/results')
        self.folder.mkdir(parents=True,exist_ok=False)
        self.markers=PhaseMarkers(self.folder/'timing')
        self.start=time.perf_counter();self.stage='setup';self.last=None
        self.stop=threading.Event();self.peak=0;self.proc=psutil.Process()
        self.thread=threading.Thread(target=self.watch,daemon=True);self.thread.start()
    def emit(self,stage,**kw):
        self.stage=stage;self.last=utc()
        row=dict(utc=self.last,stage=stage,elapsed_s=time.perf_counter()-self.start,**kw)
        dump(self.folder/'status.json',row)
        with (self.folder/'progress.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
        print(json.dumps(row),flush=True)
    def watch(self):
        while not self.stop.wait(5):
            rss=self.proc.memory_info().rss;self.peak=max(self.peak,rss)
            dump(self.folder/'heartbeat.json',dict(utc=utc(),stage=self.stage,last_numerical_event=self.last,
                 RSS_bytes=rss,peak_RSS_bytes=self.peak,available_bytes=psutil.virtual_memory().available,
                 note='Heartbeat is not numerical progress.'))
    def close(self):self.stop.set();self.thread.join()

class LinearBackend:
    def __init__(self,kind):
        self.kind=kind;self.dp=None;self.da=None;self.info={}
        if kind=='gpu':
            import ngsolve.gpu as gpu
            if gpu.backend!='cuda' or not gpu.GetGPUDevice().has_float64:
                raise RuntimeError('A real CUDA FP64 device is required; no fallback')
            self.info=dict(backend=gpu.backend,device=gpu.GetGPUDevice().name,precision='float64')
    def update(self,mat,pre,refresh,device_mat=None):
        times={}
        if self.kind=='gpu':
            self.da=None
            t=time.perf_counter();self.da=device_mat if device_mat is not None else mat.CreateDeviceMatrix();times['matrix_to_device']=time.perf_counter()-t
            if refresh or self.dp is None:
                self.dp=None
                t=time.perf_counter();self.dp=pre.CreateDeviceMatrix();times['preconditioner_to_device']=time.perf_counter()-t
            self.info.update(matrix=str(self.da.GetOperatorInfo()),preconditioner=str(self.dp.GetOperatorInfo()))
        else:self.da,self.dp=mat,pre
        return times
    def solve(self,rhs,mat,free,tol,events=None):
        t=time.perf_counter()
        if self.kind=='gpu':
            b=self.da.CreateColVector();b.data=rhs
        else:b=rhs
        transfer_in=time.perf_counter()-t
        norm=float(np.linalg.norm(rhs.FV().NumPy()[free]))
        if norm==0:
            zero=rhs.CreateVector();zero[:]=0
            return zero,dict(iterations=0,actual_relative_residual=0.,cg_s=0.,transfer_in_s=transfer_in,transfer_out_and_check_s=0.)
        total_steps=0;cg_s=0.;checks_s=0.;attempts=[];sol=None
        for retry in range(3):
            cg=CGSolver(self.da,pre=self.dp,tol=tol,maxiter=900,printrates=False)
            t=time.perf_counter()
            if retry==0:sol=cg.Solve(b)
            else:cg.Solve(b,sol=sol,initialize=False)
            # Norm synchronizes before timing is stopped; data stays on the device.
            ng.Norm(sol);cg_s+=time.perf_counter()-t;total_steps+=cg.iterations
            t=time.perf_counter();host=rhs.CreateVector();host.data=sol
            residual=rhs.CreateVector();residual.data=mat*host-rhs
            rel=float(np.linalg.norm(residual.FV().NumPy()[free])/norm)
            checks_s+=time.perf_counter()-t
            attempts.append(dict(iterations=cg.iterations,actual_relative_residual=rel))
            if rel<=max(1e-8,10*tol):break
            if events:events.emit('CG_resume',attempt=retry+1,actual_relative_residual=rel)
        if rel>max(1e-8,10*tol):raise RuntimeError(f'CG actual residual failed: {rel}')
        return host,dict(iterations=total_steps,actual_relative_residual=rel,cg_s=cg_s,
                        transfer_in_s=transfer_in,transfer_out_and_check_s=checks_s,attempts=attempts,tolerance=tol)

def load_case(case):
    src=PROJECT/'reference/fields'/case
    cfg=json.loads((src/'config/case3d.json').read_text(encoding='utf-8-sig'))
    settings=json.loads((src/'runs/state/result.json').read_text())
    meshfile=src/'runs/state/mesh.vol'
    mesh=ng.Mesh(str(meshfile))
    fes=ng.H1(mesh,order=settings['order'],dirichlet='outer')
    assert fes.ndof==settings['DOF']
    return mesh,fes,cfg,settings,meshfile

def solve(mesh,fes,cfg,*,backend='cpu',initial=None,events=None,save=True,setup_backend=None,
          context_out=None,reuse_residual=True,reuse_context=None):
    started=time.perf_counter();times=collections.defaultdict(float)
    inv=InverseSteel();phi=ng.GridFunction(fes);phi.vec[:]=0
    if initial is not None:phi.vec.data=initial
    free=np.asarray(fes.FreeDofs(),dtype=bool)
    markers=events.markers if events is not None else NoMarkers()
    with markers.phase('setup_preparation'):
        if reuse_context is None:
            setup=TangentSetup(mesh,fes,cfg,inv,kind=setup_backend,markers=markers)
        else:
            old=reuse_context['cfg']
            if (reuse_context['mesh'] is not mesh or reuse_context['fes'] is not fes or
                old['layout']!=cfg['layout'] or old['ROI']!=cfg['ROI'] or old['mur']!=cfg['mur'] or set(old['magnets'])!=set(cfg['magnets']) or
                setup_backend!='gpu-assembly' or reuse_context['setup'].kind!=setup_backend):
                raise RuntimeError('Fixed-mesh reuse contract failed')
            setup=reuse_context['setup'];setup.set_markers(markers)
            setup.residual_form=form(mesh,fes,cfg,inv);setup.other=form(mesh,fes,cfg,inv)
            # Br enters only the residual; tangent depends on phi, steel law and mur.
            # Every new solve refreshes its exact tangent and preconditioner on step 0.
    a=setup.residual_form
    r=phi.vec.CreateVector();tmp=r.CreateVector();zero=r.CreateVector();zero[:]=0
    with markers.phase('source_residual'):
        t=time.perf_counter();a.Apply(zero,r);times['source_residual']=time.perf_counter()-t
    source=float(np.linalg.norm(r.FV().NumPy()[free]));assert source>0
    # For a cold start r already is R(phi_0). Each accepted line search also
    # computes exactly R(phi_{k+1}); retain that native residual for the next
    # convergence check and linear solve. Never reuse a rejected trial.
    residual_ready=bool(reuse_residual and initial is None)
    residual_counts=dict(source_evaluations=1,iteration_evaluations=0,line_search_evaluations=0,
                         reused_iteration_residuals=0,enabled=bool(reuse_residual))
    times['nonlinear_residual']=0.
    linear=LinearBackend(backend);history=[];need_refresh=False
    for it in range(35):
        if residual_ready:
            residual_counts['reused_iteration_residuals']+=1
        else:
            with markers.phase('nonlinear_residual'):
                t=time.perf_counter();a.Apply(phi.vec,r);times['nonlinear_residual']+=time.perf_counter()-t
            residual_counts['iteration_evaluations']+=1
        norm=float(np.linalg.norm(r.FV().NumPy()[free]));rel=norm/source
        if events:events.emit('Newton',iteration=it,relative_residual=rel)
        if rel<1e-12:break
        refresh=it%2==0 or need_refresh
        timers0=timer_snapshot();t=time.perf_counter()
        mat,pre=setup.assemble(phi.vec,refresh)
        assembly=time.perf_counter()-t
        times['tangent_and_BDDC_refresh' if refresh else 'tangent_only']+=assembly
        native=timer_delta(timers0,timer_snapshot())
        with markers.phase('device_update'):
            for k,v in linear.update(mat,pre,refresh,device_mat=setup.device_matrix).items():times[k]+=v
        tol=min(1e-4,max(1e-12,.1*rel))
        with markers.phase('CG_transfers_and_residual_check'):
            delta,stats=linear.solve(r,mat,free,tol,events)
        for k in ('cg_s','transfer_in_s','transfer_out_and_check_s'):times[k]+=stats[k]
        need_refresh=stats['iterations']>160
        before=phi.vec.FV().NumPy().copy();alpha=1.
        for ls in range(18):
            phi.vec.FV().NumPy()[:]=before-alpha*delta.FV().NumPy()
            with markers.phase('line_search_residual'):
                t=time.perf_counter();a.Apply(phi.vec,tmp);times['line_search_residual']+=time.perf_counter()-t
            residual_counts['line_search_evaluations']+=1
            new=float(np.linalg.norm(tmp.FV().NumPy()[free]))
            if new<norm*(1-1e-4*alpha):break
            alpha*=.5
        else:raise RuntimeError('Newton line search failed')
        if reuse_residual:
            r,tmp=tmp,r
            residual_ready=True
        else:
            residual_ready=False
        row=dict(iteration=it,relative_residual=rel,BDDC_refreshed=refresh,assembly_s=assembly,
                 alpha=alpha,line_search_trials=ls+1,linear=stats,native_timers=native)
        history.append(row)
        if events:
            dump(events.folder/'Newton_history.json',history)
            events.emit('Newton_accepted',iteration=it,relative_residual=rel,CG_iterations=stats['iterations'],alpha=alpha)
    else:raise RuntimeError('Unconverged Newton iteration limit')
    solve_s=time.perf_counter()-started
    with markers.phase('field_ROI'):
        t=time.perf_counter();pts,w=roi_points(cfg);xyz=pts*.001
        mapped=mesh(xyz[:,0],xyz[:,1],xyz[:,2])
        B=np.asarray(field(mesh,phi,cfg,inv)(mapped)).reshape(-1,3)
        metrics=analyze(B,w,pts,cfg['objective']);times['ROI']=time.perf_counter()-t
    mapping={'mapped_'+key:mapped[key] for key in ('x','y','z','nr','VorB','facetnr','eb')}
    roi_samples=dict(B_T=B,points_mm=pts,weights=w,**mapping)
    result=dict(complete=True,backend=backend,device=linear.info,DOF=fes.ndof,order=fes.globalorder,
                nonlinear_relative_residual=rel,Newton_updates=len(history),CG_iterations=sum(r['linear']['iterations'] for r in history),
                solver_wall_s=solve_s,total_wall_s=time.perf_counter()-started,timing_s=dict(times),metrics=metrics,
                history=history,material_inverse=inv.metadata,setup=setup.info(),residual_reuse=residual_counts,
                fixed_mesh_setup_reused=reuse_context is not None,
                timing_note='Internal timers are diagnostic; Windows NTFS phase markers provide authoritative wall time')
    if events and save:
        phi.Save(str(events.folder/'potential.sol'))
        np.savez_compressed(events.folder/'ROI.npz',**roi_samples)
        dump(events.folder/'result.json',result)
        events.emit('complete',backend=backend,mean_mT=metrics['mean_mT'],J=metrics['J'],solver_wall_s=solve_s)
    if context_out is not None:
        if context_out:raise ValueError('context_out must be empty; do not replace a live context')
        context_out.update(mesh=mesh,fes=fes,cfg=cfg,phi=phi,setup=setup,linear=linear,inv=inv,
                           cfg_snapshot=json.dumps(cfg,sort_keys=True,separators=(',',':'),allow_nan=False),
                           phi_sha256=hashlib.sha256(phi.vec.FV().NumPy().tobytes()).hexdigest(),
                           roi_samples=roi_samples,converged=True,nonlinear_relative_residual=rel)
    return phi,result

def main():
    p=argparse.ArgumentParser();p.add_argument('--case',default='cold',choices=['cold','p5','baseline','outer'])
    p.add_argument('--backend',choices=['cpu','gpu'],required=True);p.add_argument('--threads',type=int,default=8)
    p.add_argument('--setup-backend',choices=SETUP_CHOICES,default=os.environ.get('NGSOLVE_SETUP_BACKEND','stock'))
    p.add_argument('--label',required=True);args=p.parse_args()
    ng.SetNumThreads(args.threads);ev=Events(ROOT/'results'/args.label)
    try:
        mesh,fes,cfg,settings,meshfile=load_case(args.case)
        dump(ev.folder/'settings.json',dict(case=args.case,backend=args.backend,threads=args.threads,BLAS_threads=1,
             mesh_sha256=hashlib.sha256(meshfile.read_bytes()).hexdigest(),cold_start=True,ngsolve=ng.__version__,setup_backend=args.setup_backend,
             numerical_conditions='Original order, quadrature, material, Newton/CG accuracy and refresh rules'))
        with ng.TaskManager():solve(mesh,fes,cfg,backend=args.backend,events=ev,setup_backend=args.setup_backend)
    except BaseException:
        dump(ev.folder/'failure.json',dict(error=traceback.format_exc()));raise
    finally:ev.close()
if __name__=='__main__':main()
