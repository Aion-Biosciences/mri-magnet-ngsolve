"""Local stationary-branch trial: feasibility then constrained height maximization."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import json,time,traceback,csv
import numpy as np
from scipy.optimize import minimize
from height_engine import HeightEngine,emit,update_status,utc
R=Path(__file__).resolve().parents[1]


def main():
    validation=json.loads((R/'results/gradient_validation.json').read_text())
    assert validation['passed'], 'Verified constraint Jacobian required'
    started=time.perf_counter();engine=HeightEngine();trial=json.loads((R/'config/trial.json').read_text())
    p0=np.array(trial['initial_parameters']);q0=engine.state(p0,True)
    roots=engine.fit.roots(q0['coeff']);roots=[z for z in roots if engine.fit.evaluate(q0['coeff'],z)['hessian_T_per_mm2'][1,1]<0]
    assert roots,'No initial negative-curvature branch'
    z0=trial['initial_z_mm'];y0=np.r_[p0,z0/10.];scale=1e-3
    g0,j0,initial=engine.evaluate43(y0,True)
    engine.save_candidate(initial,'initial')
    (R/'results/initial_objective.json').write_text(json.dumps(initial,indent=2),encoding='utf-8')
    accepted=[];best=None;latest=initial;feasibility_result=None;optimizer_result=None
    phase_count={'feasibility':0,'height_optimizer':0}
    # Physical acceptance tolerances are inherited unchanged; calibration is a separate saved report.

    def evaluate(y,gradient=True):
        if (R/'STOP').exists():raise InterruptedError('User stop flag at evaluation boundary')
        if time.perf_counter()-started>2700:raise TimeoutError('Bounded trial 2700 s guard at evaluation boundary')
        result=engine.evaluate43(y,gradient)
        with (R/'results/constraint_requests.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(result[2])+'\n');f.flush()
        return result

    def record_step(y,phase):
        nonlocal best,latest
        g,j,rec=evaluate(y,False);phase_count[phase]+=1
        rec.update(iteration=len(accepted)+1,phase_iteration=phase_count[phase],phase=phase)
        rec['strength_bounds_feasible']=max(rec['strengths'])<=3.+1e-8
        rec['fitted_constraint_feasible']=rec['fitted_constraint_feasible'] and rec['strength_bounds_feasible'] and rec['horizontal_monitor_passed']
        rec['branch_curvature_z_negative']=rec['hessian_T_per_mm2'][1][1]<0
        rec['nearest_vertical_root_mm']=min(rec['stationary_roots_z_mm'],key=lambda z:abs(z-rec['z_mm'])) if rec['stationary_roots_z_mm'] else None
        accepted.append(rec);latest=rec
        with (R/'results/iterations.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(rec)+'\n');f.flush()
        path=R/'results/iterations.csv';new=not path.exists()
        with path.open('a',newline='',encoding='utf-8') as f:
            writer=csv.writer(f)
            if new:writer.writerow(['iteration','phase','phase_iteration','evaluation','utc','z_mm','B_mT','gx_T_per_mm','gz_T_per_mm','feasible_fit','angles_deg','strengths','pair_angles_deg','pair_strengths','elapsed_s'])
            writer.writerow([rec['iteration'],phase,rec['phase_iteration'],rec['evaluation'],rec['utc'],rec['z_mm'],rec['B_native_T']*1000,*g,rec['fitted_constraint_feasible'],json.dumps(rec['angles_deg']),json.dumps(rec['strengths']),json.dumps(rec['pair_angles_deg']),json.dumps(rec['pair_strengths']),rec['elapsed_s']]);f.flush()
        engine.save_candidate(rec,'latest')
        if rec['fitted_constraint_feasible'] and rec['branch_curvature_z_negative'] and (best is None or rec['z_mm']>best['z_mm']):
            best=rec;engine.save_candidate(rec,'best')
        update_status(stage=phase,iteration=rec['iteration'],phase_iteration=rec['phase_iteration'],z_mm=rec['z_mm'],
                      gradient_T_per_mm=g.tolist(),B_mT=rec['B_native_T']*1000,theta_deg=rec['angles_deg'],strengths=rec['strengths'],
                      state_evaluations=engine.objective_evaluations,best_z_mm=best['z_mm'] if best else None)
        emit('accepted_height_step',iteration=rec['iteration'],phase=phase,z_mm=rec['z_mm'],B_mT=rec['B_native_T']*1000,
             gradient_T_per_mm=g.tolist(),feasible_fit=rec['fitted_constraint_feasible'],state_evaluations=engine.objective_evaluations,elapsed_s=rec['elapsed_s'])
        if rec['fitted_constraint_feasible'] and not rec['branch_curvature_z_negative']:
            raise RuntimeError('Tracked z-maximum branch lost negative curvature')

    def serial(result):
        return dict(success=bool(result.success),message=str(result.message),status=int(result.status),iterations=int(result.nit),
                    objective_calls=int(result.nfev),gradient_calls=int(result.njev),x=result.x.tolist(),fun=float(result.fun))
    failure=None
    try:
        engine.phase='feasibility'
        bounds42=[(-3.,3.)]*42
        def disk_value(v):return 9.-v[:21]**2-v[21:42]**2
        def disk_jac(v):return np.c_[-2*np.diag(v[:21]),-2*np.diag(v[21:42])]
        disk42=dict(type='ineq',fun=disk_value,jac=disk_jac)
        con42=dict(type='eq',fun=lambda p:evaluate(np.r_[p,z0/10.])[0][1:2]/scale,
                  jac=lambda p:evaluate(np.r_[p,z0/10.])[1][1:2,:42]/scale)
        result=minimize(lambda p:.5*np.sum((p-p0)**2),p0,jac=lambda p:p-p0,method='SLSQP',bounds=bounds42,
                        constraints=[con42,disk42],options=dict(maxiter=5,ftol=1e-10),callback=lambda p:record_step(np.r_[p,z0/10.],'feasibility'))
        feasibility_result=serial(result);y=np.r_[result.x,z0/10.]
        gg,_,rr=evaluate(y,True)
        if abs(gg[1])>=1e-9 or not rr['horizontal_monitor_passed'] or max(rr['strengths'])>3.+1e-8:raise RuntimeError('Initial feasibility did not reach recovered gz equality and gx-monitor tolerance')
        engine.save_candidate(rr,'feasible_initial');best=rr;engine.save_candidate(rr,'best')
        emit('feasibility_complete',z_mm=z0,gradient_T_per_mm=gg.tolist(),iterations=result.nit)
        engine.phase='height_optimizer';budget=trial.get('iteration_budget_remaining',30)-result.nit
        con43=dict(type='eq',fun=lambda y:evaluate(y)[0][1:2]/scale,jac=lambda y:evaluate(y)[1][1:2,:]/scale)
        result=minimize(lambda y:-y[-1],y,jac=lambda y:np.r_[np.zeros(42),-1.],method='SLSQP',
                        bounds=bounds42+[tuple(v/10. for v in trial['height_bounds_mm'])],constraints=[con43,dict(type='ineq',fun=lambda y:disk_value(y[:42]),jac=lambda y:np.c_[disk_jac(y[:42]),np.zeros(21)])],options=dict(maxiter=budget,ftol=1e-10),
                        callback=lambda y:record_step(y,'height_optimizer'))
        optimizer_result=serial(result)
        gg,_,rr=evaluate(result.x,True)
        if max(rr['strengths'])<=3.+1e-8 and rr['fitted_constraint_feasible'] and rr['horizontal_monitor_passed'] and rr['hessian_T_per_mm2'][1][1]<0 and (best is None or rr['z_mm']>=best['z_mm']):
            best=rr;engine.save_candidate(rr,'best')
    except Exception as exc:
        failure=dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc())
        (R/'logs/optimizer_failure.json').write_text(json.dumps(failure,indent=2),encoding='utf-8')
    # Certify an exactly in-disk final design. A numerical allowance is used only
    # for intermediate bookkeeping, never to present an over-bound final design.
    if best is not None and max(best['strengths'])>3.:
        engine.set_angles(best['components_xz']);engine.state(best['components_xz'],False)
        engine.save_candidate(best,'optimizer_best_before_roundoff_projection')
        pp=np.array(best['components_xz']);rr=np.hypot(pp[:21],pp[21:]);scale_project=np.minimum(1.,np.nextafter(3.,0.)/rr)
        pp[:21]*=scale_project;pp[21:]*=scale_project
        # One final roundoff-only bound certification is not a new search
        # iteration. Permit this saved-candidate check after the time guard.
        gg,_,projected=engine.evaluate43(np.r_[pp,best['z_mm']/10.],False)
        projected.update(strength_bounds_feasible=max(projected['strengths'])<=3.,roundoff_projection_applied=True,preprojection_strengths=best['strengths'],preprojection_iteration=best.get('iteration'))
        projected['fitted_constraint_feasible']=projected['fitted_constraint_feasible'] and projected['strength_bounds_feasible'] and projected['horizontal_monitor_passed']
        if not projected['fitted_constraint_feasible']:raise RuntimeError('Roundoff-projected final design is not feasible')
        best=projected;engine.save_candidate(best,'best')
    output=dict(feasibility=feasibility_result,height_optimizer=optimizer_result,accepted_callbacks=phase_count,
                total_accepted_callbacks=len(accepted),initial=initial,best_feasible=best,latest=latest,
                failure=failure,state_evaluations=engine.objective_evaluations,tangent_evaluations=engine.gradient_evaluations,
                elapsed_s=time.perf_counter()-started,iteration_cap=30,previous_trial_iterations=trial.get('previous_trial_iterations',0),total_iterations_all_stages=trial.get('previous_trial_iterations',0)+len(accepted),upper_window_censored=bool(best and best['z_mm']>=trial['height_bounds_mm'][1]-1e-6),
                independent_final_validation_pending=True,global_optimality_claim=False)
    (R/'results/optimizer_result.json').write_text(json.dumps(output,indent=2),encoding='utf-8')
    update_status(stage='trial_optimizer_complete',optimizer_summary=output)
    emit('trial_optimizer_complete',iterations=len(accepted),best_z_mm=best['z_mm'] if best else None,
         state_evaluations=engine.objective_evaluations,elapsed_s=output['elapsed_s'],failure=failure['message'] if failure else None,
         stop_reason=optimizer_result['message'] if optimizer_result else None)


if __name__=='__main__':main()
