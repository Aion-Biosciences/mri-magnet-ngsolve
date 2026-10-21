"""One bounded eight-variable L-BFGS-B run, max 30 accepted iterations at the new fixed positions."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import json,time,traceback
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from engine8 import Engine8,canonical,emit,update_status,utc
from stable_objective import stable_objective_change
from live_csv import append_record
from types import SimpleNamespace
from stop_control import check as check_stop,UserRequestedStop
R=Path(__file__).resolve().parents[1]
SETTINGS=json.loads((R/'config/optimization.json').read_text())
UPPER=SETTINGS['strength_bounds'][1]
PRIOR=SETTINGS['previous_completed_iterations']
LIMIT=SETTINGS['max_iterations']
assert PRIOR==0 and LIMIT==30
def save(name,data):(R/'results'/name).write_text(json.dumps(data,indent=2,default=lambda x:x.item()),encoding='utf-8')
def projected_gradient(x,g):
    p=np.array(g).copy()
    p[4:][(x[4:]<=0.+1e-12)&(g[4:]>0)]=0
    p[4:][(x[4:]>=UPPER-1e-12)&(g[4:]<0)]=0
    return p

def main():
    started=time.perf_counter();check=json.loads((R/'results/gradient_validation.json').read_text())
    assert check['passed'];assert not (R/'results/iterations.jsonl').exists(),'Do not duplicate or silently restart a run'
    engine=Engine8();counts=check['counts']
    for attr,key in [('requests','requests'),('objective_evaluations','objective_evaluations'),
        ('gradient_evaluations','gradient_evaluations'),('state_solve_calls','nonlinear_state_solve_calls'),
        ('cache_hits','cache_hits'),('newton_updates','total_Newton_updates')]:setattr(engine,attr,counts[key])
    engine.sequence=max(json.loads(s)['evaluation'] for s in (R/'results/evaluations.jsonl').read_text().splitlines())
    baseline=json.loads((R/'results/initial.json').read_text());x0=np.array(baseline['parameters'])
    base_field=np.load(SETTINGS['objective_reference_ROI'])['B'];engine.g.Load(str(R/'results/initial.sol'))
    initial_vector=engine.g.vec.FV().NumPy().copy();engine.initial_vector=initial_vector.copy()
    engine.states[canonical(x0).tobytes()]=dict(theta=x0.copy(),vector=initial_vector,
        J=baseline['relative_variance'],gradient=np.array(baseline['gradient']),record=baseline)
    engine.best=dict(theta=x0.copy(),vector=initial_vector.copy(),J=baseline['relative_variance'],record=baseline)
    engine.g.Save(str(R/'checkpoints/best.sol'))
    (R/'checkpoints/best.json').write_text(json.dumps(baseline,indent=2),encoding='utf-8')
    update_status(mesh_rebuild_required=False,mesh_rebuilt=True,gradient_validation_pending=False,old_mesh_reused=False,mesh_reused_within_run=True,process_local_point_cache_rebuilt=True)
    engine.phase='optimizer';accepted=[];optimizer_start=time.perf_counter();before=engine.counts();scale=1e6
    completed_fun_calls=0
    def fun(x):
        nonlocal completed_fun_calls
        check_stop()
        j,g,record=engine.evaluate(x,gradient=True)
        field=engine.locations.evaluate_prepared(engine.b,engine.prepared,engine.mesh,engine.revision)
        shifted=stable_objective_change(field,base_field,engine.w)
        with (R/'results/optimizer_calls.jsonl').open('a') as f:
            f.write(json.dumps(dict(utc=utc(),evaluation=record['evaluation'],parameters=canonical(x).tolist(),
                shifted_objective=scale*shifted,raw_J=j,gradient=g.tolist(),
                raw_projected_gradient_inf=float(np.max(abs(projected_gradient(np.array(x),g))))))+'\n')
        completed_fun_calls+=1
        check_stop()
        return scale*shifted,scale*g
    def callback(x):
        j,g,record=engine.evaluate(x,gradient=True);x=canonical(x)
        row=dict(iteration=len(accepted)+1,utc=utc(),elapsed_s=time.perf_counter()-optimizer_start,
            theta_deg=record['theta_deg'],strengths=record['strengths'],parameters=x.tolist(),
            RMS_ppm=record['RMS_ppm'],mean_B_T=record['mean_B_T'],relative_variance=j,
            raw_projected_gradient_inf=float(np.max(abs(projected_gradient(x,g)))),
            source_evaluation=record['evaluation'],state_residual=record['state_solve']['final_relative_residual'],
            total_objective_evaluations=engine.objective_evaluations,
            optimizer_new_objective_evaluations=engine.objective_evaluations-before['objective_evaluations'],
            optimizer_new_gradient_evaluations=engine.gradient_evaluations-before['gradient_evaluations'])
        row['cumulative_iterations']=PRIOR+row['iteration']
        accepted.append(row)
        append_record(R/'results/iterations.csv',row,['iteration','cumulative_iterations','utc','elapsed_s','theta_deg','strengths','mean_B_T','RMS_ppm','raw_projected_gradient_inf','state_residual','total_objective_evaluations','optimizer_new_objective_evaluations'])
        with (R/'results/iterations.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
        save('progress.json',dict(stage='optimizer',latest=row,best=engine.best['record'],counts=engine.counts()))
        update_status(stage='optimizer_iteration',optimizer_iteration=len(accepted),cumulative_iterations=PRIOR+len(accepted),elapsed_optimizer_s=row['elapsed_s'],
            theta_deg=row['theta_deg'],strengths=row['strengths'],RMS_ppm=row['RMS_ppm'],mean_B_T=row['mean_B_T'],
            raw_projected_gradient_inf=row['raw_projected_gradient_inf'])
        emit('optimizer_iteration',**row)
        check_stop()
        if len(accepted) in [3,5,10]:
            estimate=dict(completed_iterations=len(accepted),elapsed_s=row['elapsed_s'],
                additional_iteration_cap_minutes=row['elapsed_s']/len(accepted)*LIMIT/60,
                remaining_minutes=row['elapsed_s']/len(accepted)*(LIMIT-len(accepted))/60,
                excludes='Derivative checks, final cold start and sensitivity validation')
            save('optimizer_time_estimate.json',estimate);emit('optimizer_time_estimate',**estimate)
    user_stop=None
    try:
        result=minimize(fun,x0,jac=True,method='L-BFGS-B',callback=callback,
            bounds=[(None,None)]*4+[(0.,UPPER)]*4,
            options=dict(maxiter=LIMIT,gtol=1e-5,ftol=1e-12,maxls=20,maxcor=10))
    except UserRequestedStop as exc:
        user_stop=str(exc)
        engine.g.vec.FV().NumPy()[:]=engine.best['vector'];engine.set_angles(engine.best['theta'])
        field=engine.locations.evaluate_prepared(engine.b,engine.prepared,engine.mesh,engine.revision)
        result=SimpleNamespace(success=False,status=99,message='USER_REQUESTED_STOP: '+user_stop,
            nit=len(accepted),nfev=completed_fun_calls,njev=completed_fun_calls,
            x=engine.best['theta'],fun=scale*stable_objective_change(field,base_field,engine.w))
        save('user_stop.json',dict(reason=user_stop,accepted_iterations=len(accepted),
            completed_objective_calls=completed_fun_calls,current_evaluation_completed=True,
            pending_candidate_discarded=False,method='Cooperative stop at completed evaluation boundary',utc=utc()))
    wall=time.perf_counter()-optimizer_start
    finish(engine,result,accepted,before,wall,started,baseline)
    if user_stop:
        out=json.loads((R/'results/optimizer_result.json').read_text());out['user_requested_stop']=True
        save('optimizer_result.json',out)

def finish(engine,result,accepted,before,wall,started,baseline):
    best=engine.best['record'];x=np.array(best['parameters'])
    assert np.all(x[4:]>=0.-1e-13) and np.all(x[4:]<=UPPER+1e-13)
    engine.g.vec.FV().NumPy()[:]=engine.best['vector'];engine.set_angles(x)
    warmfield=engine.locations.evaluate_prepared(engine.b,engine.prepared,engine.mesh,engine.revision)
    engine.g.Save(str(R/'results/final_warm.sol'))
    out=dict(method='L-BFGS-B',success=bool(result.success),status=int(result.status),message=str(result.message),
        actual_iterations=int(result.nit),prior_iterations=PRIOR,cumulative_iterations=PRIOR+int(result.nit),max_iterations=LIMIT,scipy_objective_calls=int(result.nfev),
        scipy_gradient_calls=int(result.njev),objective_scale=1e6,objective_offset=SETTINGS['objective_reference_J'],optimizer_memory_reset=True,optimizer_state_restored=False,
        scaled_gtol=1e-5,raw_gtol=1e-11,ftol=1e-12,optimizer_s=wall,counts_before=before,counts_after=engine.counts(),
        best=best,returned_parameters=canonical(result.x).tolist(),returned_scaled_shifted_objective=float(result.fun),
        strength_bounds=[0.,UPPER],active_lower_indices=np.flatnonzero(abs(x[4:])<1e-7).tolist(),
        active_upper_indices=np.flatnonzero(abs(x[4:]-UPPER)<1e-7).tolist(),
        mean_field_lower_bound=None,shape_angles_deg=[0]*4,stage2_executed=False)
    save('optimizer_result.json',out)
    emit('optimizer_complete',success=out['success'],message=out['message'],actual_iterations=out['actual_iterations'],
        objective_calls=out['scipy_objective_calls'],theta_deg=best['theta_deg'],strengths=best['strengths'],
        mean_mT=best['mean_B_T']*1000,RMS_ppm=best['RMS_ppm'],optimizer_s=wall)
    engine.phase='final_cold_check';j,g,cold=engine.evaluate(x,gradient=True,cold=True)
    coldfield=engine.locations.evaluate_prepared(engine.b,engine.prepared,engine.mesh,engine.revision)
    engine.g.Save(str(R/'results/final_cold.sol'))
    delta=np.linalg.norm(coldfield-warmfield,axis=-1)
    verification=dict(cold=cold,warm=best,max_ROI_vector_difference_T=float(delta.max()),
        RMS_vector_difference_T=float(np.sqrt(np.sum(engine.w*delta**2))),
        RMS_ppm_difference=cold['RMS_ppm']-best['RMS_ppm'],mean_B_difference_T=cold['mean_B_T']-best['mean_B_T'],
        raw_projected_gradient_inf=float(np.max(abs(projected_gradient(x,g)))))
    assert verification['max_ROI_vector_difference_T']<1e-7
    assert abs(verification['RMS_ppm_difference'])<.1
    save('cold_verification.json',verification)
    np.savez_compressed(R/'results/final_ROI.npz',B=coldfield,x_mm=engine.x,z_mm=engine.z,weights=engine.w)
    save('run_counts.json',dict(**engine.counts(),optimizer_iterations=out['actual_iterations'],
        optimizer_s=wall,current_process_s=time.perf_counter()-started,
        cold_check_s=cold['total_s'],gradient_validation_s=json.loads((R/'results/gradient_validation.json').read_text())['elapsed_s']))
    update_status(stage='optimizer_and_cold_complete',optimizer_iteration=out['actual_iterations'],
        theta_deg=cold['theta_deg'],strengths=cold['strengths'],RMS_ppm=cold['RMS_ppm'],mean_B_T=cold['mean_B_T'],
        optimizer_success=out['success'],optimizer_termination=out['message'],elapsed_optimizer_s=wall,
        validation_pending=True)
    emit('cold_verification_complete',RMS_ppm=cold['RMS_ppm'],mean_mT=cold['mean_B_T']*1000,
        cold_warm_RMS_delta=verification['RMS_ppm_difference'],raw_projected_gradient_inf=verification['raw_projected_gradient_inf'])

if __name__=='__main__':
    try:main()
    except BaseException:
        (R/'logs/run_failure.log').write_text(traceback.format_exc(),encoding='utf-8');raise
