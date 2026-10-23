"""Twelve variables, validated shape/vertical/horizontal adjoint, at most 30 accepted steps."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import csv,json,time,hashlib,traceback
import numpy as np
from scipy.optimize import minimize
from shape_adjoint import ShapeEvaluator
from design_coordinates import physical_initial,from_physical,to_physical,chain_gradient,certified_local_box
from evaluate_stage2 import solve,resource_policy
from mesh_kernel import geometry
from case_spec import read_case,layout
from telemetry import ROOT,emit,status,atomic_json,utc
from stop_control import SafeStop,check_stop
class Rebase(Exception):pass

def fresh_reference(p,epoch):
    check_stop();cfg=read_case();dest=ROOT/'evaluations'/f'rebase_{epoch:03d}';dest.mkdir(exist_ok=False)
    t=time.perf_counter();status(stage='remeshing',epoch=epoch,angles_deg=np.rad2deg(p[:4]).tolist(),heights_mm=(p[4:8]*1000).tolist(),xs_mm=(p[8:]*1000).tolist())
    mesh,areas=geometry(cfg,layout(cfg,np.rad2deg(p[:4]),p[4:8]*1000,p[8:]*1000),.960,.65);mesh_s=time.perf_counter()-t;mesh.ngmesh.Save(str(dest/'mesh.vol'))
    fes,g,law,state=solve(mesh,cfg,np.rad2deg(p[:4]),f'rebase_{epoch:03d}',p[4:8]*1000,p[8:]*1000);g.Save(str(dest/'solution.sol'))
    atomic_json(dest/'rebase.json',dict(utc=utc(),design_physical=p.tolist(),angles_deg=np.rad2deg(p[:4]).tolist(),heights_mm=(p[4:8]*1000).tolist(),xs_mm=(p[8:]*1000).tolist(),mesh_s=mesh_s,state=state,areas=areas,total_s=time.perf_counter()-t))
    emit('cold_rebase_complete',epoch=epoch,mesh_s=mesh_s,state_s=state['nonlinear_solve_s'],total_s=time.perf_counter()-t)
    return dest

def main():
    check_stop();validation=json.loads((ROOT/'validation/gradient12.json').read_text());assert validation['passed']
    release=json.loads((ROOT/'validation/optimization_release.json').read_text());assert release['released']
    for name,sha in release['method_sha256'].items():assert hashlib.sha256((ROOT/'code'/name).read_bytes()).hexdigest()==sha,name
    cfg=read_case();assert cfg['execution']['optimization_authorized'];settings=json.loads((ROOT/'config/optimization.json').read_text());limit=settings['max_iterations'];assert limit==30
    started=time.perf_counter();policy=resource_policy();iteration=0;calls=0;epoch=0;best=None;epochs=[];stop_reason=None;converged=False
    p=physical_initial();y=from_physical(p);ev=ShapeEvaluator(ROOT/'reference/initial_mesh.vol',ROOT/'checkpoints/reference_adjoint/solution.sol',p,epoch)
    scale=settings['objective_scale'];last_accepted=None
    def save_iteration(row):
        with (ROOT/'results/iterations.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(row)+'\n');f.flush()
        path=ROOT/'results/iterations.csv';exists=path.exists();fields=['iteration','evaluation_count','epoch','utc','elapsed_s','RMS_ppm','mean_B_T','center_Bmag_T','angles_deg','heights_mm','xs_mm','gradient_optimizer_coordinates_norm_inf','projected_gradient_optimizer_coordinates_norm_inf','relative_residual','mesh_min_det','mesh_max_relative_condition','minimum_yoke_gap_mm','minimum_clearance_mm']
        with path.open('a',newline='',encoding='utf-8') as f:
            w=csv.DictWriter(f,fieldnames=fields)
            if not exists:w.writeheader()
            w.writerow({k:json.dumps(row[k]) if isinstance(row[k],list) else row[k] for k in fields});f.flush()
    def projected_gradient(yy,g):
        pg=np.array(g).copy()
        for j in range(4,12):
            if (yy[j]<=1e-10 and pg[j]>0) or (yy[j]>=1-1e-10 and pg[j]<0):pg[j]=0
        return pg
    try:
        while iteration<limit:
            check_stop();start_iteration=iteration;cache={};base_y=from_physical(ev.base);bounds,certificate=certified_local_box(ev,base_y)
            atomic_json(ROOT/'meshes'/f'epoch_{epoch:03d}_certificate.json',dict(base_y=base_y.tolist(),bounds=bounds,**certificate));emit('local_mesh_box_certified',epoch=epoch,**certificate)
            def artificial_edge(yy):
                for j,(lo,hi) in enumerate(bounds):
                    if j<4 or lo>1e-10:
                        if yy[j]<=base_y[j]-.875*(base_y[j]-lo):return True
                    if j<4 or hi<1-1e-10:
                        if yy[j]>=base_y[j]+.875*(hi-base_y[j]):return True
                return False
            def fun(yy):
                nonlocal calls,best
                check_stop();key=np.asarray(yy,dtype=np.float64).tobytes()
                if key not in cache:
                    calls+=1;status(stage='line_search',optimizer_iterations=iteration,objective_evaluations=calls,epoch=epoch,optimization_started=True,elapsed_optimization_s=time.perf_counter()-started)
                    pp=to_physical(yy);value,g,r=ev.evaluate(pp,f'optimizer_e{epoch:03d}_call{calls:04d}');cg=chain_gradient(yy,g)
                    r.update(optimizer_y=np.asarray(yy).tolist(),gradient_optimizer_coordinates=cg.tolist(),objective_evaluations=calls)
                    cache[key]=(value,cg,r,ev.u.vec.FV().NumPy().copy());ev.save_checkpoint('latest_evaluation',r)
                    if best is None or value<best['relative_variance']:
                        best=dict(r,optimizer_iteration_when_observed=iteration,elapsed_optimization_s=time.perf_counter()-started);ev.save_checkpoint('best_observed',best);atomic_json(ROOT/'results/best_observed.json',best)
                    status(best_RMS_ppm=best['RMS_ppm'],best_heights_mm=best['heights_mm'],best_xs_mm=best['xs_mm'],optimizer_iterations=iteration,objective_evaluations=calls,elapsed_optimization_s=time.perf_counter()-started)
                value,cg,r,co=cache[key];ev.set_theta(np.asarray(r['design_physical']));ev.u.vec.FV().NumPy()[:]=co;ev.last=r
                return value*scale,cg*scale
            def callback(yy):
                nonlocal iteration,y,p,last_accepted
                key=np.asarray(yy,dtype=np.float64).tobytes();value,cg,r,co=cache[key];p=np.asarray(r['design_physical']);y=np.asarray(yy).copy();ev.set_theta(p);ev.u.vec.FV().NumPy()[:]=co;ev.last=r
                iteration+=1;last_accepted=r;q=r['state']['mesh_quality']
                row=dict(iteration=iteration,evaluation_count=calls,epoch=epoch,utc=utc(),elapsed_s=time.perf_counter()-started,RMS_ppm=r['RMS_ppm'],mean_B_T=r['mean_B_T'],center_Bmag_T=r['center_Bmag_T'],angles_deg=r['angles_deg'],heights_mm=r['heights_mm'],xs_mm=r['xs_mm'],gradient_optimizer_coordinates_norm_inf=float(np.max(abs(cg))),projected_gradient_optimizer_coordinates_norm_inf=float(np.max(abs(projected_gradient(y,cg)))),relative_residual=r['state']['final_relative_residual'],mesh_min_det=q['min_det'],mesh_max_relative_condition=q['max_relative_condition'],minimum_yoke_gap_mm=min(q['actual_yoke_gaps_mm']),minimum_clearance_mm=q['minimum_clearance_mm'])
                save_iteration(row);ev.save_checkpoint(f'accepted_{iteration:03d}',r);atomic_json(ROOT/'checkpoints/last_accepted.json',row);emit('optimizer_iteration',**row)
                status(stage='optimizer_iteration',optimizer_iterations=iteration,objective_evaluations=calls,**{k:v for k,v in row.items() if k not in ('utc','iteration','evaluation_count')})
                if iteration>=limit:raise SafeStop('Maximum 30 accepted optimizer iterations reached')
                check_stop()
                if artificial_edge(y) or q['min_det']<.65 or q['max_relative_condition']>2.5:raise Rebase('Local reference-mesh box/quality threshold reached')
            try:
                status(stage='optimization_running',optimization_started=True,optimizer_iterations=iteration,objective_evaluations=calls,epoch=epoch)
                result=minimize(fun,y,method='L-BFGS-B',jac=True,bounds=bounds,callback=callback,options={'maxiter':limit-iteration,'maxls':25,'ftol':settings['ftol'],'gtol':settings['gtol_scaled'],'maxcor':8,'maxfun':250})
                y=np.asarray(result.x);p=to_physical(y)
                entry=dict(epoch=epoch,success=bool(result.success),message=str(result.message),nit=int(result.nit),nfev=int(result.nfev),njev=int(result.njev),global_iterations=iteration);epochs.append(entry);atomic_json(ROOT/'results/optimizer_epochs.json',epochs)
                if artificial_edge(y) and iteration<limit:raise Rebase('Artificial local box active: remesh before a convergence decision')
                stop_reason=str(result.message);converged=bool(result.success);break
            except Rebase as why:
                if iteration==start_iteration:raise RuntimeError('Rebase requested without accepted progress')
                epochs.append(dict(epoch=epoch,message=str(why),global_iterations=iteration,accepted_this_epoch=iteration-start_iteration,optimizer_memory_restored=False));atomic_json(ROOT/'results/optimizer_epochs.json',epochs)
                before=last_accepted;epoch+=1;del ev;folder=fresh_reference(p,epoch);ev=ShapeEvaluator(folder/'mesh.vol',folder/'solution.sol',p,epoch)
                _,after,_=ev.metrics();jump=after['RMS_ppm']-before['RMS_ppm'];row=dict(utc=utc(),epoch=epoch,design_physical=p.tolist(),before_RMS_ppm=before['RMS_ppm'],after_RMS_ppm=after['RMS_ppm'],delta_RMS_ppm=jump)
                with (ROOT/'results/remesh_checks.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(row)+'\n');f.flush()
                emit('remesh_objective_jump',**row)
                if abs(jump)>max(10.,.01*before['RMS_ppm']):raise RuntimeError('Remesh objective discrepancy exceeds max(10ppm,1%); do not continue')
    except SafeStop as ex:stop_reason=str(ex)
    except BaseException as ex:
        stop_reason='ERROR: '+str(ex);(ROOT/'logs'/('optimizer12_failure_'+str(time.time_ns())+'.log')).write_text(traceback.format_exc(),encoding='utf-8');raise
    finally:
        result=dict(utc=utc(),stop_reason=stop_reason,converged=converged,accepted_iterations=iteration,objective_and_gradient_evaluations=calls,epochs=epoch+1,elapsed_s=time.perf_counter()-started,best_observed=best,last_accepted_design_physical=p.tolist(),resource_policy=policy,objective_scale=scale,optimizer='L-BFGS-B, smooth angle-dependent safe-height and separation-support x coordinates, certified local mesh boxes, remesh restarts',maximum_accepted_iterations=30,ftol=settings['ftol'],gtol_scaled=settings['gtol_scaled'],final_cold_and_accuracy_validation_pending=True)
        atomic_json(ROOT/'results/optimization_result.json',result);status(stage='optimization_stopped',optimizer_iterations=iteration,objective_evaluations=calls,stop_reason=stop_reason,converged=converged,active=False)
        emit('optimization_stopped',accepted_iterations=iteration,objective_evaluations=calls,stop_reason=stop_reason,elapsed_s=result['elapsed_s'],best_RMS_ppm=None if best is None else best['RMS_ppm'])
if __name__=='__main__':
    if (ROOT/'results/optimization_result.json').exists() or (ROOT/'results/iterations.jsonl').exists():raise SystemExit('History exists; no implicit overwrite/restart')
    lock=ROOT/'optimization.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,json.dumps({'pid':os.getpid(),'utc':utc()}).encode());os.close(fd)
    try:main()
    finally:lock.unlink()
