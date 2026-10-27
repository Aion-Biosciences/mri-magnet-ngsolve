"""Fixed-ROI source optimization only; gated on the saved FEM gradient test."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import json,time,csv,traceback
from pathlib import Path
import numpy as np
import psutil
from scipy.optimize import minimize,Bounds
from homogeneity_engine import HomogeneityEngine,ROOT
from fixed_roi_contract import source_disk_values_and_jacobian
from engine42 import emit,update_status,utc

class TimeGuard(Exception):pass
def write_json(path,data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n',encoding='utf8')

def main():
    val=json.loads((ROOT/'results/gradient_validation.json').read_text())
    if not val['passed']:raise RuntimeError('FEM gradient validation required')
    opt=json.loads((ROOT/'config/optimization.json').read_text())
    baseline=json.loads((ROOT/'results/initial_metrics.json').read_text())
    q0=np.asarray(opt['initial_parameters']);J0=baseline['relative_variance']
    if not J0>0:raise RuntimeError('Zero initial variance requires separate convergence assessment')
    scale=1/J0
    opt.update(objective_scale=scale,objective_scaling='J/J_initial;constant positive scale;unchanged minimizer',
        optimizer_not_started=False,optimizer_started_utc=utc())
    write_json(ROOT/'config/optimization.json',opt)
    e=HomogeneityEngine(initial_solution=str(ROOT/'results/initial_savedmesh.sol'))
    e.phase='optimizer';started=time.perf_counter();accepted=[];last={};callback_count=0
    history=ROOT/'results/optimizer_history.csv'
    fields=['iteration','utc','objective_evaluations','gradient_evaluations','RMS_ppm','mean_mT','center_mT','minimum_disk_margin','feasible','elapsed_optimizer_s','best_RMS_ppm','pair_right_angles_deg','pair_strengths','parameters']
    with history.open('w',newline='',encoding='utf8') as f:csv.DictWriter(f,fieldnames=fields).writeheader()
    def request(q):
        if time.perf_counter()-started>opt['time_guard_seconds']:raise TimeGuard('45 minute optimizer guard at evaluation boundary')
        J,g,r=e.evaluate_uniformity(q,gradient=True)
        last.update(q=np.asarray(q).copy(),J=J,g=g,record=r)
        update_status(stage='optimizer',iteration=callback_count,objective_evaluations=e.objective_evaluations,
            gradient_evaluations=e.gradient_evaluations,RMS_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,
            elapsed_optimizer_s=time.perf_counter()-started,best_RMS_ppm=e.best['record']['RMS_ppm'] if e.best else None)
        return scale*J,scale*g
    def callback(q):
        nonlocal callback_count
        callback_count+=1
        if 'q' not in last or not np.array_equal(q,last['q']):request(q)
        r=last['record']
        row=dict(iteration=callback_count,utc=utc(),objective_evaluations=e.objective_evaluations,
            gradient_evaluations=e.gradient_evaluations,RMS_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,
            center_mT=r['center_Bmag_T']*1000,minimum_disk_margin=r['minimum_strength_disk_margin'],
            feasible=r['strength_constraints_passed'],elapsed_optimizer_s=time.perf_counter()-started,
            best_RMS_ppm=e.best['record']['RMS_ppm'] if e.best else None,
            pair_right_angles_deg=r['pair_angles_deg'],pair_strengths=r['pair_strengths'],parameters=q.tolist())
        accepted.append(row)
        with history.open('a',newline='',encoding='utf8') as f:
            csv.DictWriter(f,fieldnames=fields).writerow({k:json.dumps(v) if isinstance(v,list) else v for k,v in row.items()});f.flush()
        write_json(ROOT/'checkpoints/latest_iteration.json',row)
        update_status(stage='optimizer_iteration',**row)
        emit('optimizer_iteration',**{k:v for k,v in row.items() if k not in ('parameters','pair_right_angles_deg','pair_strengths')})
    result=None;exception=None
    try:
        result=minimize(request,q0,jac=True,method='SLSQP',bounds=Bounds(np.full(42,-3.),np.full(42,3.)),
            constraints=[dict(type='ineq',fun=lambda q:source_disk_values_and_jacobian(q)[0],jac=lambda q:source_disk_values_and_jacobian(q)[1])],
            callback=callback,options=dict(maxiter=opt['max_iterations'],ftol=opt['ftol_scaled'],disp=False))
        reason=str(result.message)
    except TimeGuard as exc:reason=str(exc);exception='TimeGuard'
    except Exception as exc:
        reason=str(exc);exception=type(exc).__name__
        (ROOT/'logs/optimizer_failure.txt').write_text(traceback.format_exc(),encoding='utf8')
    if e.best is None:raise RuntimeError('No feasible state retained')
    best=e.best
    e.g.vec.FV().NumPy()[:]=best['vector'];e.set_angles(best['theta']);e.g.Save(str(ROOT/'results/final_best_warm.sol'))
    report=dict(optimizer='SLSQP',objective='relative variance |B|;fixed ROI;no linear detrending',ROI=e.config['ROI'],
        solver_success=bool(result.success) if result is not None else False,stop_reason=reason,exception=exception,
        scipy_status=int(result.status) if result is not None else None,
        scipy_iterations=int(result.nit) if result is not None else None,
        callback_iterations=callback_count,objective_evaluations=e.objective_evaluations,gradient_evaluations=e.gradient_evaluations,
        requests=e.requests,cache_hits=e.cache_hits,elapsed_optimizer_s=time.perf_counter()-started,
        peak_working_set_bytes=getattr(psutil.Process().memory_info(),'peak_wset',psutil.Process().memory_info().rss),
        initial=baseline,best_feasible=best['record'],best_parameters=best['theta'].tolist(),
        optimizer_returned_parameters=result.x.tolist() if result is not None else None,
        optimizer_returned_gradient_scaled=result.jac.tolist() if result is not None else None,
        constraints='21 strength disks<=9;box[-3,3] component guards;no field lower bound;no stationary gradients',
        actual_objective_scale=scale,stopping_not_global_optimum=True)
    write_json(ROOT/'results/optimizer_result.json',report)
    update_status(stage='optimization_finished_validation_pending',iteration=callback_count,stop_reason=reason,
        solver_success=report['solver_success'],best_RMS_ppm=best['record']['RMS_ppm'],mean_mT=best['record']['mean_B_T']*1000,
        elapsed_optimizer_s=report['elapsed_optimizer_s'])
    emit('optimization_finished',iterations=callback_count,evaluations=e.objective_evaluations,reason=reason,
        best_RMS_ppm=best['record']['RMS_ppm'],mean_mT=best['record']['mean_B_T']*1000,elapsed_s=report['elapsed_optimizer_s'])

if __name__=='__main__':main()
