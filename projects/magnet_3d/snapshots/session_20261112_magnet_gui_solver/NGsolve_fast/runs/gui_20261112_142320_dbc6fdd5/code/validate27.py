"""Limited but measured total-gradient validation for the new27-angle model."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import gc,json,time,traceback
from pathlib import Path
import numpy as np
import ngsolve as ng
from rect_design import build,INITIAL
from candidate_api import Evaluator
from accelerated_solver import solve,Events
from forward3d import dump,form,field,utc
from shape_adjoint import gradient
from shape_motion import GeometryMotion
from observation import Observation
from roi_objective import analyze
R=Path(__file__).resolve().parents[1]
def emit(stage,**kw):
    row=dict(utc=utc(),stage=stage,**kw);dump(R/'validation/current_stage.json',row);print(json.dumps(row),flush=True)
def main():
    ev=Evaluator();r=ev.evaluate(INITIAL,'validation_initial_gpu',cold=True);ctx=ev.context
    emit('initial_GPU_complete',metrics=r['metrics'],host_s=r['host_elapsed_s'],residual=r['nonlinear_relative_residual'])
    mesh,fes,cfg,phi=[ctx[k] for k in ('mesh','fes','cfg','phi')]
    points=np.array([v.point for v in mesh.vertices]);ids=np.array([[v.nr for v in e.vertices] for e in mesh.Elements(ng.VOL)])
    pts=points[ids];J=(pts[:,1:]-pts[:,0,None,:]).transpose(0,2,1);sv=np.linalg.svd(J,compute_uv=False);ratios=sv[:,0]/sv[:,-1]
    meshcheck=dict(elements=mesh.ne,vertex_jacobian_condition_max=float(ratios.max()),percentiles=np.percentile(ratios,[50,95,99,99.9]).tolist(),
        minimum_vertex_singular_length_mm=float(sv[:,-1].min()*1000),host_s=r['host_elapsed_s'],solver_s=r['total_wall_s'],
        note='Vertex tetrahedron quality; curved Jacobians additionally checked during FEM integration')
    dump(R/'validation/mesh_performance.json',meshcheck);emit('mesh_performance',**meshcheck)
    del pts,J,sv,ids,points;gc.collect()
    adj=gradient(ctx);assert adj['complete'] and len(adj['gradients_per_variable']['J'])==27
    dump(R/'validation/initial_adjoint.json',adj)
    t=time.perf_counter();native=form(mesh,fes,cfg,ctx['inv']);native.AssembleLinearization(phi.vec)
    gm=ctx['setup'].storage.mat;nv,ni,np_=native.mat.CSR();gv,gi,gp=gm.CSR()
    assert np.array_equal(ni,gi) and np.array_equal(np_,gp)
    nv=np.asarray(nv);gv=np.asarray(gv)
    tangent=dict(relative_Frobenius=float(np.linalg.norm(nv-gv)/np.linalg.norm(nv)),max_relative_to_scale=float(np.max(abs(nv-gv))/np.max(abs(nv))),wall_s=time.perf_counter()-t)
    assert tangent['relative_Frobenius']<1e-10 and tangent['max_relative_to_scale']<1e-9,tangent
    emit('native_CPU_GPU_tangent_match',**tangent);del native,nv,gv,gm;gc.collect()
    parallel=json.loads((R/'validation/runtime_policy.json').read_text())
    assert parallel['passed'] and parallel['selected_threads']>=1
    result=dict(passed=True,initial_GPU=r,native_CPU_GPU_tangent=tangent,shared_adjoint=adj,shared_Taylor_executed_this_run=False,
        inherited_validation_source="source/validation_inheritance.json",mesh_performance=meshcheck,
        validation_scope='Fresh ROI40 initial field and required27-column adjoint; fresh native CPU/GPU tangent. Unchanged kinematics and nonlinear Taylor reused explicitly from ROI36; no new Taylor field solves.',
        CPU_parallel_policy='Runtime policy selected after server inventory; one worker,BLAS1; historical Deer timing is not a server benchmark')
    dump(R/'validation/initial_field.json',result);dump(R/'validation/shared_field.json',result);emit('limited_independent_validation_passed')
if __name__=='__main__':
    __import__('runtime_threads').configure_ngsolve();start=time.monotonic()
    try:
        with ng.TaskManager():main()
    except BaseException:dump(R/'validation/shared_failure.json',dict(utc=utc(),error=traceback.format_exc()));raise
    finally:emit('validation_finished',wall_s=time.monotonic()-start)
