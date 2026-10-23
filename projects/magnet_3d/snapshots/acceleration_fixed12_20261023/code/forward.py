"""Limited cold forward trials. Same fixed 3D model, no optimization."""
import time
START=time.perf_counter()
import argparse,json,traceback
from pathlib import Path
import numpy as np
import psutil
import ngsolve as ng
from ngsolve.krylovspace import CGSolver
from benchmark import Benchmark,ROOT,dump,utc

def run(b,args):
    b.setup();b.make_roi()
    reference=b.base.copy();b.phi.vec[:]=0
    a=b.form(args.variant);pre=ng.Preconditioner(a,'bddc')
    separate=b.form(args.variant) if args.reuse_every>1 else None
    r=b.phi.vec.CreateVector();tmp=r.CreateVector();delta=r.CreateVector()
    history=[];solver_start=time.perf_counter();pre_refresh=0;linear_count=0
    with b.timed('cold_initial_residual'):a.Apply(b.phi.vec,r)
    source_norm=float(np.linalg.norm(r.FV().NumPy()[b.free]));finalrel=None;need_refresh=False
    for it in range(35):
        with b.timed('nonlinear_residual'):a.Apply(b.phi.vec,r)
        norm=float(np.linalg.norm(r.FV().NumPy()[b.free]));rel=norm/source_norm;finalrel=rel
        row={'iteration':it,'relative_nonlinear_residual':rel};history.append(row)
        b.emit('Newton',iteration=it,relative_residual=rel)
        if rel<1e-12:break
        refresh=(it%args.reuse_every==0) or need_refresh
        if refresh:
            with b.timed('tangent_and_BDDC_refresh'):a.AssembleLinearization(b.phi.vec)
            matrix=a.mat;pre_refresh+=1
        else:
            with b.timed('tangent_only_reuse_BDDC'):separate.AssembleLinearization(b.phi.vec)
            matrix=separate.mat
        tol=1e-12 if not args.inexact else min(1e-4,max(1e-12,.1*rel))
        with b.timed('linear_CG'):
            cg=CGSolver(matrix,pre=pre.mat,tol=tol,maxiter=900,printrates=False)
            delta=cg.Solve(r);linear_count+=cg.iterations
            tmp.data=matrix*delta-r
            lrel=float(np.linalg.norm(tmp.FV().NumPy()[b.free])/norm)
        if lrel>max(1e-8,10*tol):raise RuntimeError(f'Linear residual too large: {lrel}')
        need_refresh=cg.iterations>160
        before=b.phi.vec.FV().NumPy().copy();alpha=1.
        for ls in range(18):
            b.phi.vec.FV().NumPy()[:]=before-alpha*delta.FV().NumPy()
            with b.timed('nonlinear_line_search_residual'):a.Apply(b.phi.vec,tmp)
            new=float(np.linalg.norm(tmp.FV().NumPy()[b.free]))
            if new<norm*(1-1e-4*alpha):break
            alpha*=.5
        else:raise RuntimeError('Line search failed')
        row.update(CG_tolerance=tol,CG_iterations=cg.iterations,linear_relative_residual=lrel,BDDC_refreshed=refresh,alpha=alpha,line_search_trials=ls+1)
        with b.timed('checkpoint_output'):
            b.phi.Save(str(b.out/'checkpoint.sol'));dump(b.out/'history.json',history)
        b.emit('Newton_accepted',**row)
    else:raise RuntimeError('Newton limit; no converged result')
    solver_seconds=time.perf_counter()-solver_start
    with b.timed('final_ROI_and_center'):
        current=b.phi.vec.FV().NumPy().copy();J,rhs,B=b.objective_gradient(current);Bref=(b.G@reference).reshape(-1,3)
        center=np.asarray(b.B(b.mesh(0.,0.,.018))).reshape(3)
        metrics=b.metrics(B);mref=b.metrics(Bref)
        compare={'field_max_absolute_T':float(np.max(abs(B-Bref))),'field_relative_L2':float(np.linalg.norm(B-Bref)/np.linalg.norm(Bref)),
                 'CV_difference_ppm':metrics['CV_ppm']-mref['CV_ppm'],'mean_difference_mT':metrics['mean_mT']-mref['mean_mT'],
                 'coefficient_relative_L2':float(np.linalg.norm(current-reference)/np.linalg.norm(reference))}
    with b.timed('independent_original_residual_check'):
        b.original.Apply(b.phi.vec,tmp);original_res=float(np.linalg.norm(tmp.FV().NumPy()[b.free])/source_norm)
    assert original_res<1e-12 and compare['field_relative_L2']<1e-9 and abs(compare['CV_difference_ppm'])<.001
    # Exact same-condition warm reuse is just a residual test, not a changed-geometry solve.
    with b.timed('identical_state_warm_residual_check'):a.Apply(b.phi.vec,tmp)
    with b.timed('final_output'):
        b.phi.Save(str(b.out/'potential.sol'));np.savez_compressed(b.out/'ROI_final.npz',B_T=B,weights=b.weights)
        dump(b.out/'history.json',history)
    b.stop.set();b.watchthread.join();mem=b.proc.memory_info();host=psutil.cpu_times();cpu=b.proc.cpu_times();elapsed=time.perf_counter()-START
    own=cpu.user+cpu.system-b.cpu0.user-b.cpu0.system
    result={'utc':utc(),'complete':True,'arguments':vars(args),'DOF':b.fes.ndof,'elements':b.mesh.ne,'order':b.model['order'],'cold_initial_state':'all phi DOFs exactly zero; loaded reference used only for comparison',
            'Newton_updates':len(history)-1,'CG_iterations_total':linear_count,'BDDC_refreshes':pre_refresh,'nonlinear_relative_residual':finalrel,'original_form_relative_residual':original_res,
            'timing_s':dict(b.times),'solver_loop_wall_s':solver_seconds,'Python_entry_total_s':elapsed,'unattributed_s':elapsed-sum(b.times.values()),'history':history,
            'metrics':metrics,'center_Bxyz_T':center.tolist(),'center_Bmag_mT':float(np.linalg.norm(center)*1000),'difference_vs_original_saved_cold':compare,
            'memory':{'peak_RSS_bytes':mem.peak_wset,'peak_private_bytes':mem.peak_pagefile},'mean_other_busy_logical_cores':max(0,(host.user+host.system-b.host0.user-b.host0.system-own)/elapsed),
            'scope':'Full cold solve on already saved identical mesh; total includes Python imports/load/FES/material setup/ROI cache and derivative checks/output. Does not generate a new mesh, dense depth diagnostics or figures. Solver loop includes checkpoints and progress writes.',
            'nonlinear_tolerance':1e-12,'optimization_iterations':0,'GPU':False,'MPI':False,'threads':args.threads,'BLAS_threads':1}
    dump(b.out/'result.json',result);b.emit('complete_cold',Newton=len(history)-1,CG=linear_count,BDDC_refreshes=pre_refresh,solver_s=solver_seconds,total_s=elapsed,**metrics,differences=compare)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--tag',required=True);ap.add_argument('--threads',type=int,default=8);ap.add_argument('--variant',choices=['original','split'],default='split');ap.add_argument('--reuse-every',type=int,default=1);ap.add_argument('--inexact',action='store_true');args=ap.parse_args()
    args.model='depth60_boundary480_p4';args.mode='forward';ng.SetNumThreads(args.threads);b=Benchmark(args)
    try:
        with ng.TaskManager():run(b,args)
    except BaseException as e:
        b.stop.set();b.watchthread.join();dump(b.out/'failure.json',{'utc':utc(),'error':repr(e),'timing_s':dict(b.times)});(b.out/'failure.log').write_text(traceback.format_exc());b.emit('failed',error=repr(e));raise
if __name__=='__main__':main()
