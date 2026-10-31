"""Production two-RHS gradient, using the separately validated ALE calculus."""
import time
import numpy as np
import ngsolve as ng
from adjoint import Observation,GeometryMotion,residual_shape,require_converged_state
from accelerated_solver import LinearBackend
from forward3d import form
from material_inverse import InverseSteel
from setup_runtime import TangentSetup
from phase_markers import NoMarkers

def gradient(mesh,fes,cfg,phi,backend='gpu',emit=lambda *a,**k:None,compare_cpu=False,mapped_points=None,
             setup_backend=None,markers=None):
    started=time.perf_counter();inv=InverseSteel();free=np.asarray(fes.FreeDofs(),bool)
    a=form(mesh,fes,cfg,inv);residual=require_converged_state(a,phi,free)
    emit('adjoint_ROI');obs=Observation(mesh,fes,cfg,mapped_points=mapped_points);values,rhs,B=obs.values_rhs(phi)
    sample_error=None
    if mapped_points is not None:
        sample_error=float(np.max(np.abs(B-mapped_points['B_T'])))
        if sample_error>=1e-12:raise RuntimeError(f'Forward/adjoint ROI samples disagree: {sample_error} T')
    markers=markers or NoMarkers()
    emit('adjoint_tangent')
    with markers.phase('adjoint_setup_preparation'):
        setup=TangentSetup(mesh,fes,cfg,inv,kind=setup_backend,markers=markers)
    t=time.perf_counter();mat,pre=setup.assemble(phi.vec,True);assembly=time.perf_counter()-t
    linear=LinearBackend(backend)
    with markers.phase('adjoint_device_update'):
        transfer=linear.update(mat,pre,True,device_mat=setup.device_matrix)
    lambdas={};stats={};agreement={}
    for key,b in rhs.items():
        emit('adjoint_CG',objective=key);b.FV().NumPy()[~free]=0
        with markers.phase('adjoint_CG_'+key):
            lam,st=linear.solve(b,mat,free,1e-12)
        if st['actual_relative_residual']>=1e-9:raise RuntimeError('Adjoint true residual exceeds 1e-9')
        lambdas[key]=lam;stats[key]=st
        if compare_cpu:
            cpu_a=form(mesh,fes,cfg,inv);cpu_pre=ng.Preconditioner(cpu_a,'bddc')
            cpu_a.AssembleLinearization(phi.vec)
            cpu=LinearBackend('cpu');cpu.update(cpu_a.mat,cpu_pre.mat,True)
            other,cs=cpu.solve(b,cpu_a.mat,free,1e-12)
            error=float(np.linalg.norm((lam.FV().NumPy()-other.FV().NumPy())[free])/ng.Norm(other))
            if error>=1e-9:raise RuntimeError('CPU/GPU adjoint mismatch')
            agreement[key]=dict(relative_solution_error=error,cpu=cs)
    emit('adjoint_shape_derivatives');motion=GeometryMotion(mesh,cfg,obs.elements)
    gradients={key:[] for key in rhs}
    for j in range(10):
        d=np.eye(10)[j];V=motion.make(direction=d)
        r=residual_shape(mesh,fes,cfg,inv,phi,V,motion.dbr(d))
        for key,lam in lambdas.items():gradients[key].append(-float(lam.FV().NumPy()[free]@r.FV().NumPy()[free]))
    return dict(complete=True,backend=backend,values=values,gradients_per_radian=gradients,
        angles10_rad=cfg['angles10_rad'],base_nonlinear_residual=residual,linear=stats,
        tangent_s=assembly,transfer_s=transfer,total_s=time.perf_counter()-started,CPU_agreement=agreement,
        saved_sample_max_error_T=sample_error,
        setup=setup.info(),timing_note='Internal timers are diagnostic; Windows phase markers provide authoritative wall time',
        method='Exact saved forward sample mapping and local ALE derivative on the current remeshed field; mesh generator itself is not differentiated')
