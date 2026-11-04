"""Sequential paired CPU/CUDA measurements on one identical converged tangent."""
import argparse, time, statistics
import numpy as np
import ngsolve as ng
from accelerated_solver import ROOT, Events, load_case, LinearBackend, timer_snapshot, timer_delta
from forward3d import form, dump
from material_inverse import InverseSteel

def main():
    p=argparse.ArgumentParser();p.add_argument('--case',default='cold');p.add_argument('--state',default='p4_cpu_t8_v2')
    p.add_argument('--label',required=True);p.add_argument('--threads',type=int,default=8);args=p.parse_args()
    ng.SetNumThreads(args.threads);ev=Events(ROOT/'results'/args.label)
    try:
        with ng.TaskManager():
            mesh,fes,cfg,_,_=load_case(args.case);inv=InverseSteel()
            phi=ng.GridFunction(fes);phi.Load(str(ROOT/'results'/args.state/'potential.sol'))
            free=np.asarray(fes.FreeDofs(),bool)
            plain=form(mesh,fes,cfg,inv);full=form(mesh,fes,cfg,inv);pre=ng.Preconditioner(full,'bddc')
            assembly=[]
            for repeat in range(3):
                ev.emit('assembly_pair',repeat=repeat)
                t=time.perf_counter();plain.AssembleLinearization(phi.vec);simple_s=time.perf_counter()-t
                before=timer_snapshot();t=time.perf_counter();full.AssembleLinearization(phi.vec);full_s=time.perf_counter()-t
                assembly.append(dict(tangent_only_s=simple_s,tangent_and_BDDC_s=full_s,
                                     incremental_BDDC_estimate_s=full_s-simple_s,native=timer_delta(before,timer_snapshot())))
            b=phi.vec.CreateVector();zero=b.CreateVector();zero[:]=0;full.Apply(zero,b);b.FV().NumPy()[~free]=0
            solutions={};measurements=[]
            cpu=LinearBackend('cpu');gpu=LinearBackend('gpu')
            cpu.update(full.mat,pre.mat,True);transfers=gpu.update(full.mat,pre.mat,True)
            # Alternate the order to reduce drift from thermal/background load.
            for repeat in range(3):
                for backend in ([cpu,gpu] if repeat%2==0 else [gpu,cpu]):
                    ev.emit('CG_fixed_tangent',backend=backend.kind,repeat=repeat)
                    x,stats=backend.solve(b,full.mat,free,1e-12,ev)
                    solutions[backend.kind]=x.FV().NumPy().copy()
                    measurements.append(dict(backend=backend.kind,repeat=repeat,**stats))
            relative=float(np.linalg.norm(solutions['cpu']-solutions['gpu'])/np.linalg.norm(solutions['cpu']))
            assert relative<1e-9
            applies=[]
            for backend in (cpu,gpu):
                v=backend.da.CreateColVector();v.data=b;out=v.CreateVector()
                for name,op in [('sparse_matvec',backend.da),('BDDC_apply',backend.dp)]:
                    out.data=op*v;ng.Norm(out)
                    samples=[]
                    for repeat in range(5):
                        t=time.perf_counter()
                        for _ in range(10):out.data=op*v
                        ng.Norm(out);samples.append((time.perf_counter()-t)/10)
                    applies.append(dict(backend=backend.kind,operator=name,seconds_per_apply=samples,median_s=statistics.median(samples)))
            report=dict(complete=True,case=args.case,threads=args.threads,BLAS_threads=1,precision='float64',
                        DOF=fes.ndof,assembly=assembly,CG=measurements,apply=applies,transfers_s=transfers,
                        CPU_GPU_solution_relative_error=relative,GPU_operators=gpu.info,
                        timing_notes='Assembly pairs estimate incremental BDDC cost. Native timer snapshots were nonmonotonic/inconsistent in this build and are diagnostic only; use perf_counter wall times, not native deltas. CG includes synchronization. Transfers and actual CPU residual checks are separate.')
            dump(ev.folder/'result.json',report);ev.emit('complete',CPU_GPU_solution_relative_error=relative)
    finally:ev.close()

if __name__=='__main__':main()
