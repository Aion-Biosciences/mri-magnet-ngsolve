"""GPU optimization entry point. Defaults to dry-run; validated readiness is required."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import argparse,json,time,traceback,hashlib
from pathlib import Path
import numpy as np
from cylinder_design import build,INITIAL,BOUNDS
ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads(p.read_text())
def write(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n')
def physics_hash():
    c=build();c.pop('authorization',None)
    return hashlib.sha256(json.dumps(c,sort_keys=True).encode()).hexdigest()
def check_ready():
    s=read(ROOT/'config/experiment.json')
    if not s.get('optimization_authorized'):raise RuntimeError('Optimization is not enabled in this prepared run')
    if s.get('configuration_confirmation_pending'):raise RuntimeError('Physical conditions need confirmation')
    p=ROOT/'validation/field_readiness.json'
    if not p.is_file():raise RuntimeError('GPU field, total sensitivity and boundary checks are not completed')
    proof=read(p)
    assert proof['passed'] and proof['physics_sha256']==physics_hash()
    for k in ('native_CPU_GPU_tangent','all_active_total_gradient','nonlinear_Taylor','fixed_outer_geometry_verified','converged_fields_only'):
        if not proof[k]:raise RuntimeError('Missing numerical validation: '+k)
    return s,proof

def main():
    p=argparse.ArgumentParser();p.add_argument('--optimize',action='store_true');a=p.parse_args()
    if not a.optimize:
        print(json.dumps(dict(mode='dry-run',variables=len(INITIAL),strength_variables=0,
            physical_magnets=len(build()['magnets']),initial_degrees=np.rad2deg(INITIAL).tolist(),
            bounds_degrees=np.rad2deg(BOUNDS).tolist(),physics_sha256=physics_hash(),new_FEM_solves=0),indent=2));return
    spec,proof=check_ready()
    from scipy.optimize import minimize
    import ngsolve as ng
    from candidate_api import Evaluator,outer_fd,EvaluationBudget
    from shape_adjoint import gradient
    from datetime import datetime,timezone
    __import__('runtime_threads').configure_ngsolve()
    if (ROOT/'optimization_summary.json').exists():raise RuntimeError('Existing optimization cannot be overwritten')
    evaluator=Evaluator();cache={};counter=0;iterations=0;best=None;started=time.perf_counter();last=started
    def emit(event,**kw):
        row=dict(utc=datetime.now(timezone.utc).isoformat(),event=event,elapsed_s=time.perf_counter()-started);row.update(kw)
        with (ROOT/'logs/optimization.jsonl').open('a') as f:f.write(json.dumps(row,allow_nan=False)+'\n');f.flush()
        write(ROOT/'status_optimization.json',row);print(json.dumps(row),flush=True)
    def evalq(q,need_gradient=False):
        nonlocal counter,best
        key=tuple(np.asarray(q,float));item=cache.get(key)
        if item is not None and (not need_gradient or 'gradients' in item):return item
        live=(evaluator.context is not None and tuple(evaluator.context['cfg']['design_variables'])==key)
        if item is not None and live:
            label=item['label'];r=item['result']
        else:
            counter+=1;label=f'eval_{counter:04d}';r=evaluator.evaluate(q,label)
            item=dict(label=label,q=list(key),result=r,feasible=r['metrics']['mean_mT']>=28)
        if item['feasible'] and (best is None or r['metrics']['J']<best['result']['metrics']['J']):
            best=item;write(ROOT/'best_feasible.json',best)
        emit('field_complete',evaluation=evaluator.evaluations,label=label,metrics=r['metrics'],feasible=item['feasible'],host_s=r['host_elapsed_s'],mesh_s=r['mesh_preparation_s'])
        if need_gradient:
            t=time.perf_counter();adj=gradient(evaluator.context);g={k:list(v) for k,v in adj['gradients_per_variable'].items()}
            missing=adj['missing_boundary_columns'];before=evaluator.evaluations
            if missing:raise RuntimeError('Unexpected topology boundary inside validated computational range')
            if not all(np.isfinite(v).all() for v in [np.array(g[k],float) for k in g]):raise RuntimeError('Incomplete derivative')
            item['gradients']=g;write(ROOT/'results'/label/'total_gradients.json',dict(adjoint=adj,total_gradients=g,boundary_columns=missing,field_validation_proof='validation/field_readiness.json'))
            emit('gradient_complete',label=label,seconds=time.perf_counter()-t,boundary_columns=missing,extra_field_evaluations=evaluator.evaluations-before)
        cache[key]=item;return item
    def callback(q):
        nonlocal iterations,last
        iterations+=1;v=evalq(q);now=time.perf_counter()
        emit('iteration',iteration=iterations,field_evaluations=evaluator.evaluations,metrics=v['result']['metrics'],iteration_s=now-last,best=best['label'] if best else None,angles_deg=np.rad2deg(q).tolist(),outer_support_remaining_mm=build(q)['geometry_contract']['outer_remaining_steel_mm'])
        m=v['result']['metrics'];print(f"Iteration {iterations}: J={m['J']:.9g}, mean={m['mean_mT']:.4f} mT, raw={m['total_RMS_ppm']:.1f} ppm, detrended={m['residual_RMS_ppm']:.1f} ppm, wall={now-last:.1f}s",flush=True)
        last=now
    record=dict(start_utc=datetime.now(timezone.utc).isoformat(),maximum_iterations=spec['max_accepted_iterations'],global_optimum_certified=False)
    validated=read(ROOT/'validation/initial_field.json')
    initial_item=dict(label='validation_initial_gpu',q=INITIAL.tolist(),result=validated['initial_GPU'],
        feasible=validated['initial_GPU']['metrics']['mean_mT']>=28,
        gradients=validated['shared_adjoint']['gradients_per_variable'])
    cache[tuple(INITIAL)]=initial_item
    if initial_item['feasible']:
        best=initial_item;write(ROOT/'best_feasible.json',best)
    emit('validated_initial_state_reused',label=initial_item['label'],new_field_solve=False)
    try:
        with ng.TaskManager():
            initial=evalq(INITIAL,True);scale=initial['result']['metrics']['J'];write(ROOT/'initial_evaluation.json',initial)
            result=minimize(lambda q:evalq(q)['result']['metrics']['J']/scale,INITIAL,
                jac=lambda q:np.array(evalq(q,True)['gradients']['J'])/scale,method='SLSQP',bounds=BOUNDS,
                constraints=[dict(type='ineq',fun=lambda q:evalq(q)['result']['metrics']['mean_mT']/28-1,
                                  jac=lambda q:np.array(evalq(q,True)['gradients']['mean_T'])/.028)],
                callback=callback,options=dict(maxiter=spec['max_accepted_iterations'],ftol=spec['SLSQP_ftol'],disp=True))
            record.update(success=bool(result.success),status=int(result.status),iterations=int(result.nit),message=str(result.message),
                          stop_reason='SLSQP_converged' if result.success else 'iteration_limit' if result.status==9 else 'optimizer_stopped')
    except Exception as exc:
        record.update(success=False,iterations=iterations,error=traceback.format_exc(),stop_reason='field_budget' if isinstance(exc,EvaluationBudget) else 'numerical_or_validation_failure')
    finally:
        record.update(end_utc=datetime.now(timezone.utc).isoformat(),elapsed_s=time.perf_counter()-started,
                      attempted_field_evaluations=evaluator.evaluations,best_label=best['label'] if best else None,
                      independent_final_validation_pending=True)
        write(ROOT/'optimization_summary.json',record);emit('optimization_finished',**record)

if __name__=='__main__':main()
