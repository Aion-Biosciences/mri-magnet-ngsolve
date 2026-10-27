"""Bound-feasible polar continuation. Same physics, ROI, and source sensitivities."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import json,time,csv,traceback
import numpy as np
import psutil
from scipy.optimize import minimize,Bounds
from homogeneity_engine import HomogeneityEngine,ROOT
from engine42 import emit,update_status,utc
class TimeGuard(Exception):pass
def write(path,value):path.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n',encoding='utf8')
def source(p):
    t,s=p[:20],p[20:]
    if min(s)<0 or max(s)>3:raise ValueError('Strength outside physical bounds')
    return np.r_[s*np.cos(t),s*np.sin(t)]
def chain(p,g):
    t,s=p[:20],p[20:];a,b=g[:20],g[20:]
    return np.r_[s*(-np.sin(t)*a+np.cos(t)*b),np.cos(t)*a+np.sin(t)*b]
def pg(p,g):
    out=g.copy();rad=out[20:]
    rad[(p[20:]<=1e-12)&(g[20:]>0)]=0
    rad[(p[20:]>=3-1e-12)&(g[20:]<0)]=0
    return float(np.max(abs(out)))
def main():
    def read(name):return json.loads((ROOT/name).read_text())
    assert read('results/gradient_validation.json')['passed']
    opt=read('config/optimization.json');old=read('reference/pre_continuation_optimizer.json')
    previous=read('reference/pre_continuation_candidate.json');cold=read('reference/pre_continuation_cold.json')
    baseline=read('results/initial_metrics.json');q0=np.asarray(opt['initial_parameters'])
    p0=np.r_[np.arctan2(q0[20:],q0[:20]),np.minimum(3,np.hypot(q0[:20],q0[20:]))];scale=opt['objective_scale']
    g0=np.asarray(cold['objective_stationarity_diagnostic']['source_gradient'])
    rng=np.random.default_rng(261026);d=rng.normal(size=40);d/=np.linalg.norm(d)
    probe=p0.copy();probe[20:]=2.5;h=1e-5
    fd=(g0@source(probe+h*d)-g0@source(probe-h*d))/(2*h);an=chain(probe,g0)@d
    assert abs(fd-an)<1e-11 and max(abs(source(p0)-q0))<2e-15
    test=dict(passed=True,coordinate_chain_absolute_error=float(abs(fd-an)),source_reconstruction_error=float(max(abs(source(p0)-q0))),
        same_physics_FEM_direction_test='results/gradient_validation.json',new_FEM_direction_test=False,
        reason='Analytic coordinate transform only;residual/objective/source sensitivities unchanged',
        coordinate_probe_gradient_inf_scaled=pg(p0,chain(p0,g0)*scale),coordinate_probe_is_current_FEM_gradient=False)
    write(ROOT/'results/polar_chain_validation.json',test);emit('polar_chain_verified',**test)
    e=HomogeneityEngine(initial_solution=opt['initial_solution']);e.phase='polar_continuation'
    started=time.perf_counter();accepted=[];last={};count=0
    opt.update(optimizer_not_started=False,optimizer_started_utc=utc());write(ROOT/'config/optimization.json',opt)
    fields=['iteration','utc','objective_evaluations','gradient_evaluations','RMS_ppm','mean_mT','center_mT','minimum_disk_margin','feasible','elapsed_optimizer_s','best_RMS_ppm','pair_right_angles_deg','pair_strengths','parameters']
    history=ROOT/'results/continuation_history.csv'
    with history.open('w',newline='',encoding='utf8') as f:csv.DictWriter(f,fieldnames=fields).writeheader()
    def request(p):
        if (ROOT/'STOP_REQUESTED').exists():raise TimeGuard('Cooperative stop requested at evaluation boundary')
        if time.perf_counter()-started>opt['time_guard_seconds']:raise TimeGuard('Configured bounded-polar continuation time guard at evaluation boundary')
        p=np.asarray(p);q=source(p);J,g,r=e.evaluate_uniformity(q,gradient=True)
        if not r['strength_constraints_passed']:raise RuntimeError('Polar strength violation exceeds roundoff')
        gp=chain(p,g)*scale;last.update(p=p.copy(),q=q,J=J,g=gp,record=r)
        update_status(stage='polar_continuation',continuation_iteration=count,total_iteration=old['callback_iterations']+count,
            objective_evaluations=e.objective_evaluations,RMS_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,feasible=True,
            projected_gradient_inf_scaled=pg(p,gp),elapsed_continuation_s=time.perf_counter()-started,best_RMS_ppm=e.best['record']['RMS_ppm'])
        return J*scale,gp
    def callback(p):
        nonlocal count
        count+=1
        if 'p' not in last or not np.array_equal(p,last['p']):request(p)
        r=last['record'];row=dict(iteration=old['callback_iterations']+count,utc=utc(),
            objective_evaluations=old['objective_evaluations']+e.objective_evaluations,gradient_evaluations=old['gradient_evaluations']+e.gradient_evaluations,
            RMS_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,center_mT=r['center_Bmag_T']*1000,
            minimum_disk_margin=r['minimum_strength_disk_margin'],feasible=True,elapsed_optimizer_s=old['elapsed_optimizer_s']+time.perf_counter()-started,
            best_RMS_ppm=e.best['record']['RMS_ppm'],pair_right_angles_deg=r['pair_angles_deg'],pair_strengths=r['pair_strengths'],parameters=last['q'].tolist())
        accepted.append(row)
        with history.open('a',newline='',encoding='utf8') as f:
            csv.DictWriter(f,fieldnames=fields).writerow({k:json.dumps(v) if isinstance(v,list) else v for k,v in row.items()});f.flush()
        write(ROOT/'checkpoints/latest_iteration.json',row)
        update_status(stage='polar_continuation_iteration',continuation_iteration=count,projected_gradient_inf_scaled=pg(p,last['g']),**row)
        emit('polar_continuation_iteration',continuation_iteration=count,projected_gradient_inf_scaled=pg(p,last['g']),
            **{k:v for k,v in row.items() if k not in ('parameters','pair_right_angles_deg','pair_strengths')})
    result=None;exception=None
    try:
        result=minimize(request,p0,method='L-BFGS-B',jac=True,
            bounds=Bounds(np.r_[np.full(20,-np.inf),np.zeros(20)],np.r_[np.full(20,np.inf),np.full(20,3.)]),
            callback=callback,options=dict(maxiter=opt['max_iterations'],maxls=12,ftol=opt['ftol_scaled'],gtol=opt['gtol_scaled'],maxcor=10))
        reason=str(result.message)
    except KeyboardInterrupt:reason='Controlled keyboard interruption;best completed state retained';exception='KeyboardInterrupt'
    except TimeGuard as exc:reason=str(exc);exception='TimeGuard'
    except Exception as exc:
        reason=str(exc);exception=type(exc).__name__
        (ROOT/'logs/continuation_failure.txt').write_text(traceback.format_exc(),encoding='utf8')
    if e.best is None:raise RuntimeError('No evaluated feasible continuation state')
    best=e.best;q=best['theta'];r=best['record']
    e.g.vec.FV().NumPy()[:]=best['vector'];e.set_angles(q)
    e.g.Save(str(ROOT/'results/final_selected_warm.sol'));e.g.Save(str(ROOT/'results/final_best_warm.sol'))
    write(ROOT/'results/selected_candidate.json',dict(parameters=q.tolist(),record=r,selection='best bound-feasible polar continuation state',
        projection_test_performed=False,raw_optimizer_result_preserved=True,final_strength_disk_margin=r['minimum_strength_disk_margin'],
        previous_projected_candidate_retained_in=str(ROOT.parent/'results/selected_candidate.json')))
    elapsed=time.perf_counter()-started
    report=dict(optimizer='L-BFGS-B bounded polar optimization initialized from all-right strength1 source',objective='relative variance |B|;fixed ROI;no linear detrending',
        ROI=e.config['ROI'],solver_success=bool(result.success) if result is not None else False,stop_reason=reason,exception=exception,
        scipy_status=int(result.status) if result is not None else None,scipy_iterations=int(result.nit) if result is not None else None,
        callback_iterations=old['callback_iterations']+count,continuation_callback_iterations=count,prior_callback_iterations=old['callback_iterations'],
        objective_evaluations=old['objective_evaluations']+e.objective_evaluations,gradient_evaluations=old['gradient_evaluations']+e.gradient_evaluations,
        continuation_objective_evaluations=e.objective_evaluations,continuation_gradient_evaluations=e.gradient_evaluations,requests=e.requests,cache_hits=e.cache_hits,
        elapsed_optimizer_s=old['elapsed_optimizer_s']+elapsed,elapsed_continuation_s=elapsed,
        peak_working_set_bytes=getattr(psutil.Process().memory_info(),'peak_wset',psutil.Process().memory_info().rss),
        initial=baseline,continuation_initial=previous['record'],best_feasible=r,best_parameters=q.tolist(),
        optimizer_returned_parameters=source(result.x).tolist() if result is not None else None,
        optimizer_returned_polar_parameters=result.x.tolist() if result is not None else None,
        optimizer_returned_gradient_scaled=result.jac.tolist() if result is not None else None,
        projected_polar_gradient_inf_scaled=pg(result.x,result.jac) if result is not None else None,
        gtol_scaled=opt['gtol_scaled'],ftol_scaled=opt['ftol_scaled'],
        constraints='20 strengths in[0,3];20 periodic angles;no field floor;no stationary-gradient constraints',
        actual_objective_scale=scale,stopping_not_global_optimum=True)
    write(ROOT/'results/optimizer_result.json',report)
    with (ROOT/'reference/pre_continuation_history.csv').open(newline='',encoding='utf8') as f:prior=list(csv.DictReader(f))
    with (ROOT/'results/optimizer_history.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(prior)
        w.writerows({k:json.dumps(v) if isinstance(v,list) else v for k,v in row.items()} for row in accepted)
    update_status(stage='polar_continuation_finished_validation_pending',continuation_iteration=count,total_iteration=report['callback_iterations'],
        stop_reason=reason,solver_success=report['solver_success'],best_RMS_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,
        elapsed_continuation_s=elapsed,projected_polar_gradient_inf_scaled=report['projected_polar_gradient_inf_scaled'])
    emit('polar_continuation_finished',iterations=count,evaluations=e.objective_evaluations,reason=reason,
        success=report['solver_success'],RMS_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,
        projected_gradient_inf_scaled=report['projected_polar_gradient_inf_scaled'],elapsed_s=elapsed)
if __name__=='__main__':main()
