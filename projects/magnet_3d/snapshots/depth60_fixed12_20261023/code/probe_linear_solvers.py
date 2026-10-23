"""One converged tangent-system probe: direct Cholesky versus CPU BDDC-CG; no optimization."""
import time,json,argparse
from pathlib import Path
import numpy as np
import ngsolve as ng
from ngsolve.krylovspace import CGSolver
from evaluate3d import Run,ROOT,dump
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--source',required=True);ap.add_argument('--tag',required=True);args=ap.parse_args()
    src=ROOT/'runs'/args.source;saved=json.loads((src/'result.json').read_text());opts=saved['settings'].copy()
    opts.update(tag=args.tag,mesh_from=args.source,tangent_check=False)
    opts.setdefault('linear','direct')
    ng.SetNumThreads(opts['threads'])
    run=Run(argparse.Namespace(**opts))
    try:
        with ng.TaskManager():
            run.setup()
            rhs=run.res.CreateVector();rhs.data=-run.res
            run.phi.Load(str(src/'potential.sol'))
            t=time.perf_counter();pre=ng.Preconditioner(run.a,'bddc');run.a.AssembleLinearization(run.phi.vec)
            combined=time.perf_counter()-t
            run.emit('probe_matrix_BDDC_ready',seconds=combined)
            t=time.perf_counter();inv=run.a.mat.Inverse(run.fes.FreeDofs(),inverse='sparsecholesky');factor=time.perf_counter()-t
            t=time.perf_counter();direct=rhs.CreateVector();direct.data=inv*rhs;directsolve=time.perf_counter()-t
            del inv
            t=time.perf_counter();cg=CGSolver(run.a.mat,pre=pre.mat,tol=1e-12,maxiter=1000,printrates=False);sol=cg.Solve(rhs);cgtime=time.perf_counter()-t
            residual=rhs.CreateVector();residual.data=rhs-run.a.mat*sol
            error=float(np.linalg.norm((sol.FV().NumPy()-direct.FV().NumPy())[run.free])/np.linalg.norm(direct.FV().NumPy()[run.free]))
            rel=float(np.linalg.norm(residual.FV().NumPy()[run.free])/np.linalg.norm(rhs.FV().NumPy()[run.free]))
            out={'source':args.source,'ndof':run.fes.ndof,'threads':opts['threads'],'scope':'One consistent tangent at converged nonlinear state. RHS is all permanent source load, representing a simultaneous source-strength tangent. Not an objective adjoint and not a nonlinear forward timing.',
                 'assembly_plus_BDDC_setup_s':combined,'direct_factorization_s':factor,'direct_solve_s':directsolve,'CG_solve_s':cgtime,'CG_iterations':cg.iterations,
                 'CG_unpreconditioned_relative_residual':rel,'relative_potential_coefficient_error_vs_direct':error,
                 'setup_split_limit':'BDDC automatically updates during AssembleLinearization; its setup is combined with assembly, not falsely separated.',
                 'CG_history_preconditioned_residual':cg.residuals,'success':rel<1e-8 and error<1e-8}
            dump(run.out/'probe_result.json',out);run.emit('probe_complete',**{k:v for k,v in out.items() if k not in ('CG_history_preconditioned_residual','scope','setup_split_limit')})
            assert out['success']
    finally:run.stop.set();run.monitor.join()
if __name__=='__main__':main()

