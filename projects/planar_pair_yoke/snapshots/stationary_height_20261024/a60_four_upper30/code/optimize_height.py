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
    roots=engine.fit.roots(q0['coeff']);assert len(roots)==1,'Ambiguous starting stationary branch'
    z0=roots[0];y0=np.r_[p0,z0/10.];scale=1e-3
    g0,j0,initial=engine.evaluate9(y0,True)
    engine.save_candidate(initial,'initial')
    (R/'results/initial_objective.json').write_text(json.dumps(initial,indent=2),encoding='utf-8')
    accepted=[];best=None;latest=initial;feasibility_result=None;optimizer_result=None
    phase_count={'feasibility':0,'height_optimizer':0}
    reference_tolerance=[]
    diagnostic=json.loads((R/'results/initial_diagnosis.json').read_text())
    estimates=[]
    for case in diagnostic['cases']:
        for f in case['fits']:
            root=f['roots'][0];h=np.array(root['hessian_T_per_mm2']);gg=np.array(root['gradient_T_per_mm'])
            estimates.append(gg+h[:,1]*(z0-root['z_mm']))
    uncertainty=np.max(abs(np.array(estimates)-g0),axis=0)
    trial.update(recovery=dict(x_radius_mm=.8,x_points=9,x_degree=4,z_samples_mm=[9,31],z_step_mm=.05,z_spline_degree=5,z_knot_step_mm=1.),
        initial_z_mm=z0,height_bounds_mm=[10,30],constraint_scale_T_per_mm=scale,
        recovered_equality_target_T_per_mm=1e-9,
        initial_mesh_fit_boundary_gradient_envelope_T_per_mm=uncertainty.tolist(),
        provisional_physical_gradient_tolerance_T_per_mm=(2*uncertainty).tolist(),
        physical_tolerance_note='Twice observed initial mesh/boundary/recovery spread, using local Hessian to compare nearby roots; final independent checks determine evidence. Optimizer still solves each recovered gradient equality to zero.',
        optimizer='SLSQP with analytic constraint Jacobian',feasibility_maxiter=5,height_maxiter='30 minus actual feasibility iterations',
        ftol=1e-10,height_variable_scale_mm=10.,time_guard_seconds=1800,
        optimum_scope='Local continuation from the observed z≈14.32 mm saddle; no global maximum claim; upper-window solutions are censored.')
    (R/'config/trial.json').write_text(json.dumps(trial,indent=2),encoding='utf-8')

    def evaluate(y,gradient=True):
        if (R/'STOP').exists():raise InterruptedError('User stop flag at evaluation boundary')
        if time.perf_counter()-started>1800:raise TimeoutError('Bounded trial 1800 s guard at evaluation boundary')
        return engine.evaluate9(y,gradient)

    def record_step(y,phase):
        nonlocal best,latest
        g,j,rec=evaluate(y,False);phase_count[phase]+=1
        rec.update(iteration=len(accepted)+1,phase_iteration=phase_count[phase],phase=phase)
        rec['branch_curvature_z_negative']=rec['hessian_T_per_mm2'][1][1]<0
        rec['nearest_vertical_root_mm']=min(rec['stationary_roots_z_mm'],key=lambda z:abs(z-rec['z_mm'])) if rec['stationary_roots_z_mm'] else None
        accepted.append(rec);latest=rec
        with (R/'results/iterations.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(rec)+'\n');f.flush()
        path=R/'results/iterations.csv';new=not path.exists()
        with path.open('a',newline='',encoding='utf-8') as f:
            writer=csv.writer(f)
            if new:writer.writerow(['iteration','phase','phase_iteration','evaluation','utc','z_mm','B_mT','gx_T_per_mm','gz_T_per_mm','feasible_fit','angles_deg','strengths','elapsed_s'])
            writer.writerow([rec['iteration'],phase,rec['phase_iteration'],rec['evaluation'],rec['utc'],rec['z_mm'],rec['B_native_T']*1000,*g,rec['fitted_constraint_feasible'],json.dumps(rec['angles_deg']),json.dumps(rec['strengths']),rec['elapsed_s']]);f.flush()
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
        bounds8=[(None,None)]*4+[(0.,3.)]*4
        con8=dict(type='eq',fun=lambda p:evaluate(np.r_[p,z0/10.])[0]/scale,
                  jac=lambda p:evaluate(np.r_[p,z0/10.])[1][:,:8]/scale)
        result=minimize(lambda p:.5*np.sum((p-p0)**2),p0,jac=lambda p:p-p0,method='SLSQP',bounds=bounds8,
                        constraints=[con8],options=dict(maxiter=5,ftol=1e-10),callback=lambda p:record_step(np.r_[p,z0/10.],'feasibility'))
        feasibility_result=serial(result);y=np.r_[result.x,z0/10.]
        gg,_,rr=evaluate(y,True)
        if np.max(abs(gg))>=1e-9:raise RuntimeError('Initial feasibility did not reach recovered two-component equality tolerance')
        engine.save_candidate(rr,'feasible_initial');best=rr;engine.save_candidate(rr,'best')
        emit('feasibility_complete',z_mm=z0,gradient_T_per_mm=gg.tolist(),iterations=result.nit)
        engine.phase='height_optimizer';budget=30-result.nit
        con9=dict(type='eq',fun=lambda y:evaluate(y)[0]/scale,jac=lambda y:evaluate(y)[1]/scale)
        result=minimize(lambda y:-y[-1],y,jac=lambda y:np.r_[np.zeros(8),-1.],method='SLSQP',
                        bounds=bounds8+[(1.,3.)],constraints=[con9],options=dict(maxiter=budget,ftol=1e-10),
                        callback=lambda y:record_step(y,'height_optimizer'))
        optimizer_result=serial(result)
        gg,_,rr=evaluate(result.x,True)
        if rr['fitted_constraint_feasible'] and rr['hessian_T_per_mm2'][1][1]<0 and (best is None or rr['z_mm']>=best['z_mm']):
            best=rr;engine.save_candidate(rr,'best')
    except Exception as exc:
        failure=dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc())
        (R/'logs/optimizer_failure.json').write_text(json.dumps(failure,indent=2),encoding='utf-8')
    output=dict(feasibility=feasibility_result,height_optimizer=optimizer_result,accepted_callbacks=phase_count,
                total_accepted_callbacks=len(accepted),initial=initial,best_feasible=best,latest=latest,
                failure=failure,state_evaluations=engine.objective_evaluations,tangent_evaluations=engine.gradient_evaluations,
                elapsed_s=time.perf_counter()-started,iteration_cap=30,upper_window_censored=bool(best and best['z_mm']>=29.999),
                independent_final_validation_pending=True,global_optimality_claim=False)
    (R/'results/optimizer_result.json').write_text(json.dumps(output,indent=2),encoding='utf-8')
    update_status(stage='trial_optimizer_complete',optimizer_summary=output)
    emit('trial_optimizer_complete',iterations=len(accepted),best_z_mm=best['z_mm'] if best else None,
         state_evaluations=engine.objective_evaluations,elapsed_s=output['elapsed_s'],failure=failure['message'] if failure else None,
         stop_reason=optimizer_result['message'] if optimizer_result else None)


if __name__=='__main__':main()
