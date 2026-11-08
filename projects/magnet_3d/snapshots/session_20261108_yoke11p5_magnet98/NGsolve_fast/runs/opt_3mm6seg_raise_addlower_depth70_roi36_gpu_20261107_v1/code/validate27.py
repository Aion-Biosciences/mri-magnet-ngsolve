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
    obs=Observation(mesh,fes,cfg,mapped_points=ctx['roi_samples']);motion=GeometryMotion(mesh,cfg,obs.elements)
    direction=.15*np.sin(np.arange(27)+1.)
    # Keep both Taylor steps inside inherited angle bounds, including +/-pi.
    from rect_design import BOUNDS
    direction=np.where(INITIAL>BOUNDS[:,1]-1e-3,-abs(direction),direction)
    direction=np.where(INITIAL<BOUNDS[:,0]+1e-3,abs(direction),direction)
    direction/=np.linalg.norm(direction)
    velocity=ng.GridFunction(motion.vector);velocity.vec[:]=0
    for j in range(27):velocity.vec.data+=float(direction[j])*motion.make(j).vec
    base,_,_=obs.values_rhs(phi);ctx.pop('setup');ctx.pop('linear');gc.collect();rows=[]
    for h in (4e-4,1e-4):
        q=INITIAL+h*direction;deformation=ng.GridFunction(velocity.space);deformation.vec.data=h*velocity.vec;mesh.SetDeformation(deformation)
        events=Events(R/'results'/f'validation_Taylor_h{h:.7f}')
        try:
            solved,rr=solve(mesh,fes,build(q),backend='gpu',setup_backend='gpu-assembly',initial=phi.vec,events=events,save=True,reuse_residual=False)
            paired=(obs.E@solved.vec.FV().NumPy()).reshape(-1,3);actual=np.asarray(field(mesh,solved,build(q),ctx['inv'])(obs.mps)).reshape(-1,3)
            assert np.linalg.norm(actual-paired)/np.linalg.norm(actual)<1e-12
            metrics=analyze(paired,obs.weights,obs.points,cfg['objective']);row=dict(step=h,nonlinear_residual=rr['nonlinear_relative_residual'],objectives={})
            for key,value in [('J',metrics['J']),('mean_T',metrics['mean_mT']/1000)]:
                der=float(np.dot(adj['gradients_per_variable'][key],direction));rem=value-base[key]-h*der
                row['objectives'][key]=dict(derivative=der,remainder=float(rem),relative_derivative_error=float(abs(rem/h)/max(abs(der),1e-15)))
            rows.append(row);emit('combined_nonlinear_Taylor',**row)
        finally:mesh.UnsetDeformation();events.close()
    for key in ('J','mean_T'):
        rem=[abs(x['objectives'][key]['remainder']) for x in rows]
        assert rem[0]/max(rem[1],1e-30)>8 and rows[-1]['objectives'][key]['relative_derivative_error']<.03,(key,rows)
    parallel=json.loads((R/'validation/runtime_policy.json').read_text())
    assert parallel['passed'] and parallel['selected_threads']>=1
    result=dict(passed=True,initial_GPU=r,native_CPU_GPU_tangent=tangent,shared_adjoint=adj,shared_Taylor=rows,
        Taylor_direction=direction.tolist(),mesh_performance=meshcheck,
        validation_scope='27 active inner geometry/Br columns; one mixed two-step nonlinear Taylor; native CPU/GPU tangent. Outer/yoke fixed, no outer-gradient test necessary.',
        CPU_parallel_policy='Runtime policy selected after server inventory; one worker,BLAS1; historical Deer timing is not a server benchmark')
    dump(R/'validation/initial_field.json',result);dump(R/'validation/shared_field.json',result);emit('limited_independent_validation_passed')
if __name__=='__main__':
    __import__('runtime_threads').configure_ngsolve();start=time.monotonic()
    try:
        with ng.TaskManager():main()
    except BaseException:dump(R/'validation/shared_failure.json',dict(utc=utc(),error=traceback.format_exc()));raise
    finally:emit('validation_finished',wall_s=time.monotonic()-start)
