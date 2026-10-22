"""At most 30 accepted iterations; local mesh boxes are recentered, not physical bounds.

Each epoch uses validated AD/adjoint gradients. The optimizer is restarted on a
fresh reference mesh when a 3.5 degree local map radius is reached. L-BFGS memory
is deliberately discarded on remeshing; accepted iteration counts are global.
"""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import csv,datetime,hashlib,json,time,traceback
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from shape_adjoint import ShapeEvaluator
from evaluate_stage2 import solve,resource_policy
from mesh_kernel import geometry
from case_spec import read_case,layout
from telemetry import ROOT,emit,status,atomic_json,utc

class Rebase(Exception):pass
class SafeStop(Exception):pass

def reference_mesh(theta,epoch):
    cfg=read_case();folder=ROOT/'evaluations'/f'rebase_{epoch:03d}';folder.mkdir(parents=True,exist_ok=False)
    t=time.perf_counter();status(stage='remeshing',epoch=epoch)
    mesh,areas=geometry(cfg,layout(cfg,np.rad2deg(theta)),.960,.65);mesh_s=time.perf_counter()-t
    mesh.ngmesh.Save(str(folder/'mesh.vol'));fes,g,law,state=solve(mesh,cfg,np.rad2deg(theta),f'rebase_{epoch:03d}')
    g.Save(str(folder/'solution.sol'));atomic_json(folder/'rebase.json',dict(utc=utc(),angles_rad=theta.tolist(),angles_deg=np.rad2deg(theta).tolist(),mesh_s=mesh_s,state=state,areas=areas,total_s=time.perf_counter()-t))
    emit('cold_rebase_complete',epoch=epoch,mesh_s=mesh_s,state_s=state['nonlinear_solve_s'],total_s=time.perf_counter()-t)
    del mesh,fes,g,law
    return folder

def main():
    validation=json.loads((ROOT/'validation/shape_gradient_validation.json').read_text());assert validation['passed'] is True
    release=json.loads((ROOT/'validation/optimization_release.json').read_text());assert release['released']
    for name,sha in release['method_sha256'].items():assert hashlib.sha256((ROOT/'code'/name).read_bytes()).hexdigest()==sha
    cfg=read_case();assert cfg['execution']['optimization_authorized'];policy=resource_policy()
    settings=json.loads((ROOT/'config/optimization.json').read_text());limit=int(settings['max_iterations']);assert limit==30
    deadline=datetime.datetime.fromisoformat(settings['stop_after_utc']) if settings.get('stop_after_utc') else None
    run_start=time.perf_counter();iteration=0;calls=0;epoch=0;best=None;history=[];epoch_results=[]
    theta=np.deg2rad(cfg['angles']['initial_deg_left_to_right']);ev=ShapeEvaluator(ROOT/'reference/initial_mesh.vol',ROOT/'checkpoints/reference_adjoint/solution.sol',theta,epoch)
    scale=1e5;stop_reason=None;converged=False
    def stop_requested():
        return (ROOT/'STOP').exists() or (deadline is not None and datetime.datetime.now(datetime.timezone.utc)>=deadline)
    def save_iteration(row):
        history.append(row)
        with (ROOT/'results/iterations.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(row)+'\n');f.flush()
        path=ROOT/'results/iterations.csv';exists=path.exists()
        with path.open('a',newline='',encoding='utf-8') as f:
            writer=csv.DictWriter(f,fieldnames=['iteration','evaluation_count','epoch','utc','elapsed_s','RMS_ppm','mean_B_T','center_Bmag_T','angles_deg','gradient_norm_inf','mesh_min_det','mesh_max_relative_condition'])
            if not exists:writer.writeheader()
            writer.writerow({k:json.dumps(row[k]) if isinstance(row[k],list) else row[k] for k in writer.fieldnames});f.flush()
    try:
        while iteration<limit:
            local_start_iteration=iteration;cache={};last_accepted=None;initial_record=None
            # The box limits deformation of this reference mesh and is removed by rebasing.
            bounds=[(float(a-np.deg2rad(4)),float(a+np.deg2rad(4))) for a in ev.base]
            def fun(x):
                nonlocal calls,best,initial_record
                if stop_requested():raise SafeStop('User stop file or time reserved for final verification reached')
                key=np.asarray(x,dtype=np.float64).tobytes()
                if key not in cache:
                    calls+=1;status(stage='line_search',optimizer_iterations=iteration,objective_evaluations=calls,epoch=epoch,optimization_started=True)
                    value,gradient,record=ev.evaluate(x,f'optimizer_e{epoch:03d}_call{calls:04d}')
                    cache[key]=(value,gradient,record,ev.u.vec.FV().NumPy().copy())
                    if initial_record is None:initial_record=record
                    ev.save_checkpoint('latest_evaluation',record)
                    if best is None or value<best['relative_variance']:
                        best=dict(record,optimizer_iteration_when_observed=iteration,objective_evaluations=calls,elapsed_optimization_s=time.perf_counter()-run_start)
                        ev.save_checkpoint('best_observed',best);atomic_json(ROOT/'results/best_observed.json',best)
                    status(best_RMS_ppm=best['RMS_ppm'],optimizer_iterations=iteration,objective_evaluations=calls)
                value,gradient,record,coefficients=cache[key]
                ev.set_theta(x);ev.u.vec.FV().NumPy()[:]=coefficients;ev.last=record
                return value*scale,gradient*scale
            def callback(x):
                nonlocal iteration,last_accepted,theta
                key=np.asarray(x,dtype=np.float64).tobytes();value,gradient,record,coefficients=cache[key]
                ev.set_theta(x);ev.u.vec.FV().NumPy()[:]=coefficients;ev.last=record
                iteration+=1;theta=np.asarray(x).copy();last_accepted=record
                q=record['state']['mesh_quality'];row=dict(iteration=iteration,evaluation_count=calls,epoch=epoch,utc=utc(),elapsed_s=time.perf_counter()-run_start,RMS_ppm=record['RMS_ppm'],mean_B_T=record['mean_B_T'],center_Bmag_T=record['center_Bmag_T'],angles_deg=np.rad2deg(theta).tolist(),gradient_norm_inf=float(np.max(abs(gradient))),mesh_min_det=q['min_det'],mesh_max_relative_condition=q['max_relative_condition'])
                save_iteration(row);ev.save_checkpoint(f'accepted_{iteration:03d}',record);atomic_json(ROOT/'checkpoints/last_accepted.json',row)
                emit('optimizer_iteration',**row);status(stage='optimizer_iteration',optimizer_iterations=iteration,objective_evaluations=calls,**{k:v for k,v in row.items() if k not in ('utc','iteration','evaluation_count')})
                if iteration>=limit:raise SafeStop('Maximum 30 accepted optimizer iterations reached')
                if stop_requested():raise SafeStop('User stop file or time reserved for final verification reached')
                if q['max_angle_from_base_deg']>=3.5 or q['min_det']<.65 or q['max_relative_condition']>2.5:raise Rebase('Local mesh deformation radius/quality threshold reached')
            status(stage='optimization_running',epoch=epoch,optimizer_iterations=iteration,objective_evaluations=calls,optimization_started=True)
            try:
                result=minimize(fun,theta,method='L-BFGS-B',jac=True,bounds=bounds,callback=callback,options={'maxiter':limit-iteration,'maxls':25,'ftol':1e-12,'gtol':1e-5,'maxcor':8,'maxfun':250})
                theta=np.asarray(result.x);entry=dict(epoch=epoch,success=bool(result.success),message=str(result.message),nit=int(result.nit),nfev=int(result.nfev),njev=int(result.njev),global_iterations=iteration,angles_deg=np.rad2deg(theta).tolist())
                epoch_results.append(entry);atomic_json(ROOT/'results/optimizer_epochs.json',epoch_results)
                # Projected convergence against artificial local box requires a fresh mesh.
                at_local_bound=np.max(abs(theta-ev.base))>=np.deg2rad(3.5)
                if at_local_bound and iteration<limit:raise Rebase('Local mesh box active; recenter before considering convergence')
                stop_reason=str(result.message);converged=bool(result.success);break
            except Rebase as why:
                if iteration==local_start_iteration:raise RuntimeError('Rebase requested without progress')
                epoch_results.append(dict(epoch=epoch,message=str(why),global_iterations=iteration,accepted_this_epoch=iteration-local_start_iteration,optimizer_memory_restored=False))
                atomic_json(ROOT/'results/optimizer_epochs.json',epoch_results)
                before=last_accepted;epoch+=1;del ev
                folder=reference_mesh(theta,epoch);ev=ShapeEvaluator(folder/'mesh.vol',folder/'solution.sol',theta,epoch)
                _,after,_=ev.metrics();jump=after['RMS_ppm']-before['RMS_ppm']
                emit('remesh_objective_jump',epoch=epoch,before_RMS_ppm=before['RMS_ppm'],after_RMS_ppm=after['RMS_ppm'],delta_ppm=jump)
                with (ROOT/'results/remesh_checks.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(dict(utc=utc(),epoch=epoch,angles_deg=np.rad2deg(theta).tolist(),before=before,after=after,delta_RMS_ppm=jump))+'\n');f.flush()
                # A substantial remesh discrepancy invalidates trusting further optimization.
                if abs(jump)>max(10.,.01*before['RMS_ppm']):raise RuntimeError('Remesh jump exceeds 10 ppm or 1%; refinement needed before continuation')
    except SafeStop as reason:stop_reason=str(reason)
    except BaseException as exc:
        stop_reason='ERROR: '+str(exc);(ROOT/'logs'/('optimizer_failure_'+str(time.time_ns())+'.log')).write_text(traceback.format_exc(),encoding='utf-8')
        raise
    finally:
        final=dict(utc=utc(),stop_reason=stop_reason,converged=converged,accepted_iterations=iteration,objective_and_gradient_evaluations=calls,epochs=epoch+1,elapsed_s=time.perf_counter()-run_start,best_observed=best,last_accepted_angles_rad=theta.tolist(),resource_policy=policy,objective_scale=scale,optimizer='L-BFGS-B with local mesh trust boxes and explicit remeshing restarts',gtol_scaled=1e-5,gtol_unscaled_per_rad=1e-10,ftol=1e-12,maximum_accepted_iterations=limit,final_cold_and_accuracy_validation_pending=True)
        atomic_json(ROOT/'results/optimization_result.json',final);status(stage='optimization_stopped',optimizer_iterations=iteration,objective_evaluations=calls,stop_reason=stop_reason,converged=converged)
        emit('optimization_stopped',accepted_iterations=iteration,objective_evaluations=calls,epochs=epoch+1,stop_reason=stop_reason,elapsed_s=final['elapsed_s'],best_RMS_ppm=None if best is None else best['RMS_ppm'])
if __name__=='__main__':
    if (ROOT/'results/optimization_result.json').exists() or (ROOT/'results/iterations.jsonl').exists():raise SystemExit('Existing optimizer history: no implicit overwrite or restart is permitted')
    lock=ROOT/'optimization.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,json.dumps({'pid':os.getpid(),'utc':utc()}).encode());os.close(fd)
    try:main()
    finally:lock.unlink()
