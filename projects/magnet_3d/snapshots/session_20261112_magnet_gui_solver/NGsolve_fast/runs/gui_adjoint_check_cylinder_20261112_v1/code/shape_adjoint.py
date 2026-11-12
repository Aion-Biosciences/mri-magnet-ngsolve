"""Two GPU adjoints for all24 inner angles, with explicit endpoint derivative gaps.

Production use is gated until this new curved-cylinder ALE path is verified.
No automatic claim that source-only or algebra tests establish field gradients.
"""
import time,json,hashlib
from datetime import datetime,timezone
import numpy as np
import ngsolve as ng
from observation import Observation,require_converged_state
from cylinder_design import br_derivative
from shape_motion import GeometryMotion,boundary_columns
from residual_shape import residual_shape

def gradient(ctx):
    started=time.perf_counter();mesh,fes,cfg,phi=[ctx[k] for k in ('mesh','fes','cfg','phi')]
    print(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),stage='total_adjoint_start')),flush=True)
    if json.dumps(cfg,sort_keys=True,separators=(',',':'),allow_nan=False)!=ctx['cfg_snapshot']:raise RuntimeError('Configuration changed after solve')
    if hashlib.sha256(phi.vec.FV().NumPy().tobytes()).hexdigest()!=ctx['phi_sha256']:raise RuntimeError('Field changed after solve')
    setup=ctx['setup'];linear=ctx['linear'];free=np.asarray(fes.FreeDofs(),bool)
    residual=require_converged_state(setup.residual_form,phi,free)
    obs=Observation(mesh,fes,cfg,mapped_points=ctx['roi_samples']);values,rhs,B=obs.values_rhs(phi)
    assert np.max(abs(B-ctx['roi_samples']['B_T']))<1e-12
    mat,pre=setup.assemble(phi.vec,True);linear.update(mat,pre,True,device_mat=setup.device_matrix)
    adjoints={};stats={}
    for key,b in rhs.items():
        b.FV().NumPy()[~free]=0;lam,st=linear.solve(b,mat,free,1e-12)
        assert st['actual_relative_residual']<1e-9
        adjoints[key]=lam;stats[key]=st
    missing=boundary_columns(cfg);interior=[j for j in range(len(cfg['design_variables'])) if j not in missing]
    motion=GeometryMotion(mesh,cfg,obs.elements) if interior else None
    columns=[None]*len(cfg['design_variables']);shape_times={}
    for j in interior:
        t=time.perf_counter();velocity=motion.make(j)
        dbr=mesh.MaterialCF({n:ng.CF(tuple(b)) for n,b in br_derivative(cfg,j).items()},default=ng.CF((0,0,0)))
        raw=residual_shape(mesh,fes,cfg,ctx['inv'],phi,velocity,dbr)
        columns[j]=raw.CreateVector();columns[j].data=raw
        shape_times[str(j)]=time.perf_counter()-t
        print(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),stage='shape_gradient_column',variable=j,wall_s=shape_times[str(j)])),flush=True)
    gradients={key:[None if r is None else -float(lam.FV().NumPy()[free]@r.FV().NumPy()[free]) for r in columns] for key,lam in adjoints.items()}
    return dict(complete=not missing,method='27 inner ALE shape and Br derivatives; outer and yoke fixed',
        values=values,gradients_per_variable=gradients,missing_boundary_columns=missing,
        boundary_completion_required='independent remesh one-sided second-order finite differences, h/h2 validation',
        numerical_validation_record="validation/initial_field.json",base_nonlinear_residual=residual,linear=stats,
        shape_column_wall_s=shape_times,wall_s=time.perf_counter()-started,
        ROI_explicit_shape_term='zero on all sample-containing elements')
