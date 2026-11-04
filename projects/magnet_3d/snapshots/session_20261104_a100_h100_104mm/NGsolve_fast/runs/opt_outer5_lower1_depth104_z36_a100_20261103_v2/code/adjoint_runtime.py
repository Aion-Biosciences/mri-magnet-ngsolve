"""Production two-RHS gradient, using the separately validated ALE calculus."""
import copy,hashlib,json,time
import numpy as np
import ngsolve as ng
from adjoint import Observation,GeometryMotion,residual_shape,require_converged_state
from accelerated_solver import LinearBackend
from forward3d import form
from material_inverse import InverseSteel
from setup_runtime import TangentSetup
from phase_markers import NoMarkers

def numeric_deltas(before,after):
    """Diagnostic counters/timers; unchanged dimension fields have zero delta."""
    result={}
    for key,value in after.items():
        old=before.get(key)
        if isinstance(value,dict) and isinstance(old,dict):result[key]=numeric_deltas(old,value)
        elif isinstance(value,(int,float)) and not isinstance(value,bool) and isinstance(old,(int,float)):
            result[key]=value-old
    return result


def gradient(mesh,fes,cfg,phi,backend='gpu',emit=lambda *a,**k:None,compare_cpu=False,mapped_points=None,
             setup_backend=None,markers=None,shared_context=None):
    started=time.perf_counter();free=np.asarray(fes.FreeDofs(),bool)
    markers=markers or NoMarkers()
    shared=shared_context is not None
    if shared:
        if any(shared_context.get(key) is not value for key,value in (('mesh',mesh),('fes',fes),('cfg',cfg),('phi',phi))):
            raise RuntimeError('Shared adjoint context must contain the exact forward objects')
        snapshot=json.dumps(cfg,sort_keys=True,separators=(',',':'),allow_nan=False)
        phi_sha=hashlib.sha256(phi.vec.FV().NumPy().tobytes()).hexdigest()
        if (not shared_context.get('converged') or snapshot!=shared_context.get('cfg_snapshot') or
                phi_sha!=shared_context.get('phi_sha256')):
            raise RuntimeError('Shared forward state or physical configuration changed')
        setup=shared_context['setup'];linear=shared_context['linear'];inv=shared_context['inv']
        if setup_backend is None or setup.kind!=setup_backend or linear.kind!=backend:
            raise RuntimeError('Shared forward/adjoint setup and linear backends must match explicitly')
        setup.markers=markers
        a=setup.residual_form
    else:
        inv=InverseSteel();a=form(mesh,fes,cfg,inv)
    with markers.phase('adjoint_converged_state_check'):
        residual=require_converged_state(a,phi,free)
    emit('adjoint_ROI')
    with markers.phase('adjoint_ROI_and_rhs'):
        obs=Observation(mesh,fes,cfg,mapped_points=mapped_points);values,rhs,B=obs.values_rhs(phi)
    sample_error=None
    if mapped_points is not None:
        sample_error=float(np.max(np.abs(B-mapped_points['B_T'])))
        if sample_error>=1e-12:raise RuntimeError(f'Forward/adjoint ROI samples disagree: {sample_error} T')
    emit('adjoint_tangent')
    with markers.phase('adjoint_setup_preparation'):
        if not shared:setup=TangentSetup(mesh,fes,cfg,inv,kind=setup_backend,markers=markers)
    before=copy.deepcopy(setup.info())
    # The final forward Newton tangent is generally stale. Recompute at phi*
    # and refactor its preconditioner while retaining verified structural caches.
    t=time.perf_counter();mat,pre=setup.assemble(phi.vec,True);assembly=time.perf_counter()-t
    if not shared:linear=LinearBackend(backend)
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
    emit('adjoint_shape_derivatives')
    with markers.phase('adjoint_shape_derivatives'):
        motion=GeometryMotion(mesh,cfg,obs.elements)
        gradients={key:[] for key in rhs}
        from design3d import HI
        boundary_columns=[j for j in range(27,len(cfg['angles_rad'])) if HI-cfg['angles_rad'][j]<=1e-8]
        for j in range(len(cfg['angles_rad'])):
            if j in boundary_columns:
                for key in gradients:gradients[key].append(None)
                continue
            d=np.eye(len(cfg['angles_rad']))[j];V=motion.make(direction=d)
            r=residual_shape(mesh,fes,cfg,inv,phi,V,motion.dbr(d))
            for key,lam in lambdas.items():gradients[key].append(-float(lam.FV().NumPy()[free]@r.FV().NumPy()[free]))
    after=setup.info()
    return dict(complete=not boundary_columns,boundary_fd_columns=boundary_columns,backend=backend,values=values,gradients_per_radian=gradients,
        angles_rad=cfg['angles_rad'],base_nonlinear_residual=residual,linear=stats,
        tangent_s=assembly,transfer_s=transfer,total_s=time.perf_counter()-started,CPU_agreement=agreement,
        saved_sample_max_error_T=sample_error,
        setup=after,setup_before_adjoint=before,setup_numeric_deltas=numeric_deltas(before,after),
        shared_context=dict(reused=shared,reason='retained_forward_objects' if shared else 'saved_state_reload',
            exact_tangent_refreshed=True,preconditioner_numeric_refreshed=True,stale_forward_tangent_used=False),
        timing_note='Internal timers are diagnostic; Windows phase markers provide authoritative wall time',
        method='Exact saved forward sample mapping and local ALE derivative on the current remeshed field; mesh generator itself is not differentiated')
