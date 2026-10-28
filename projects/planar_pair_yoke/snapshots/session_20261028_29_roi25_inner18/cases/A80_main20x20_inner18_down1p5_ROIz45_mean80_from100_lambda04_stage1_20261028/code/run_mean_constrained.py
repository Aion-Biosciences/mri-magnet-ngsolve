"""SLSQP with explicit mean-field inequality; only feasible states are checkpoints."""
import json,time,csv,traceback,os
import numpy as np
from scipy.optimize import minimize,Bounds
from homogeneity_engine import HomogeneityEngine,ROOT
from engine42 import emit,update_status,utc
from constraint_tools import source,polar,chain,diagnostics
class TimeGuard(Exception):pass
class PracticalPlateau(Exception):pass
def write(path,value):
 tmp=path.with_suffix('.pending');tmp.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n');os.replace(tmp,path)
def main():
 opt=json.loads((ROOT/'config/optimization.json').read_text());assert opt['mean_field_lower_bound_T']>0 and opt['mean_floor_definition']=='fixed_absolute_0.080_T'
 check=json.loads((ROOT/'results/gradient_validation.json').read_text())
 assert check['routine_PDE_FD_required'] is False and check['dimension_mapping_checks_passed'] and check['objective_material_solver_kernels_preserved']
 q0=np.asarray(opt['initial_parameters']);p0=polar(q0);scale=opt['objective_scale'];bound=opt['mean_field_lower_bound_T']
 e=HomogeneityEngine(initial_solution=opt['initial_solution']);e.phase='mean_constrained_SLSQP'
 start=time.perf_counter();last={};iterations=0;rows=[]
 def evaluate(p):
  p=np.asarray(p)
  if last and np.array_equal(last['p'],p):return last
  if (ROOT/'STOP_REQUESTED').exists():raise TimeGuard((ROOT/'STOP_REQUESTED').read_text().strip() or 'Requested evaluation-boundary stop')
  if time.perf_counter()-start>opt['time_guard_seconds']:raise TimeGuard('Configured continuation guard')
  q=source(p);J,g,r=e.evaluate_uniformity(q,gradient=True);gm=np.asarray(r['sensitivity']['mean_source_gradient'])
  if e.objective_evaluations==1:
   initial=json.loads((ROOT/'results/initial_metrics.json').read_text());assert abs(r['mean_B_T']-initial['mean_B_T'])<1e-12 and abs(J-initial['weighted_objective'])<1e-12
   write(ROOT/'results/starting_agreement.json',dict(passed=True,mean_difference_T=r['mean_B_T']-initial['mean_B_T'],objective_difference=J-initial['weighted_objective'],new_weight=opt['slope_weight'],inherited_initial_parameters=q0.tolist()))
  d=diagnostics(p,g,gm,r['mean_B_T'],scale,bound)
  last.clear();last.update(p=p.copy(),q=q,J=J,g=g,gm=gm,record=r,f=J*scale,jf=chain(p,g)*scale,c=r['mean_B_T']/bound-1,jc=chain(p,gm)/bound,KKT=d)
  update_status(stage='mean_constrained_evaluation',iteration=iterations,evaluation=e.objective_evaluations,CV_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,mean_margin_mT=(r['mean_B_T']-bound)*1000,feasible=bool(r['mean_field_feasible'] and r['strength_constraints_passed']),best_feasible_CV_ppm=e.best['record']['RMS_ppm'] if e.best else None,best_feasible_mean_mT=e.best['record']['mean_B_T']*1000 if e.best else None,KKT_projected_gradient=d['projected_Lagrangian_gradient_inf'],elapsed_s=time.perf_counter()-start)
  return last
 def callback(p):
  nonlocal iterations
  d=evaluate(p);r=d['record'];iterations+=1
  row=dict(weighted_objective=r['weighted_objective'],weighted_RMS_ppm=r['weighted_RMS_ppm'],residual_RMS_ppm=r['residual_RMS_ppm'],slope_RMS_ppm=r['slope_RMS_ppm'],best_feasible_J=e.best['J'] if e.best else None,iteration=iterations,utc=utc(),objective_evaluations=e.objective_evaluations,CV_ppm=r['RMS_ppm'],RMS_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,mean_margin_mT=(r['mean_B_T']-bound)*1000,center_mT=r['center_Bmag_T']*1000,feasible=bool(r['mean_field_feasible'] and r['strength_constraints_passed']),KKT_projected_gradient=d['KKT']['projected_Lagrangian_gradient_inf'],elapsed_optimizer_s=time.perf_counter()-start,best_RMS_ppm=e.best['record']['RMS_ppm'] if e.best else None,parameters=d['q'].tolist())
  rows.append(row);write(ROOT/'checkpoints/latest_iteration.json',row);write(ROOT/'results/history.json',rows);update_status(stage='mean_constrained_iteration',**row);emit('mean_constrained_iteration',**{k:v for k,v in row.items() if k!='parameters'})
  window=opt['practical_window_iterations']
  if iterations>=opt['practical_min_iterations'] and len(rows)>window and e.best is not None:
   before=rows[-window-1]['best_feasible_J'];recent=rows[-window:]
   if before is not None and (sum(x['feasible'] for x in recent)>=8 or iterations>=opt['practical_best_feasible_stagnation_override_min_iterations']) and (before-e.best['J'])/max(before,1e-300)<opt['practical_relative_J_improvement']:
    raise PracticalPlateau('PRACTICAL_PLATEAU: best feasible weighted J improvement <0.1% over12 iterations; strict KKT diagnostic only')
 result=None;exception=None
 try:
  result=minimize(lambda p:evaluate(p)['f'],p0,jac=lambda p:evaluate(p)['jf'],method='SLSQP',bounds=Bounds(np.r_[np.full(9,-np.inf),np.zeros(9)],np.r_[np.full(9,np.inf),np.full(9,opt["strength_bounds"][1])]),constraints=[dict(type='ineq',fun=lambda p:evaluate(p)['c'],jac=lambda p:evaluate(p)['jc'])],callback=callback,options=dict(maxiter=opt['max_iterations'],ftol=opt['ftol_scaled'],disp=False))
  reason=str(result.message)
 except (TimeGuard,PracticalPlateau,KeyboardInterrupt) as ex:reason=str(ex);exception=type(ex).__name__
 except Exception as ex:
  reason=str(ex);exception=type(ex).__name__; (ROOT/'logs/failure.txt').write_text(traceback.format_exc())
 assert e.best is not None,'No feasible state completed'
 best=e.best;r=best['record'];q=best['theta'];p=polar(q);gm=np.asarray(r['sensitivity']['mean_source_gradient']);kkt=diagnostics(p,best['gradient'],gm,r['mean_B_T'],scale,bound)
 initial_record=json.loads((ROOT/'results/initial_metrics.json').read_text())
 assert not initial_record['mean_field_feasible'] or best['J']<=initial_record['weighted_objective']+1e-12,'Selected feasible point is worse than inherited feasible initial point'
 e.g.vec.FV().NumPy()[:]=best['vector'];e.set_angles(q);e.g.Save(str(ROOT/'results/final_selected_warm.sol'));e.g.Save(str(ROOT/'results/final_best_warm.sol'))
 write(ROOT/'results/selected_candidate.json',dict(parameters=q.tolist(),record=r,selection='Best completed state satisfying both mean>=fixed absolute0.080T and strength bounds',KKT=kkt))
 scipy_success=bool(result.success) if result is not None else False
 report=dict(optimizer='SLSQP bounded polar with hard per-case area-weighted mean inequality',solver_success=bool(scipy_success and kkt['mean_feasible'] and kkt['strength_feasible'] and kkt['projected_Lagrangian_gradient_inf']<=opt['gtol_scaled'] and kkt['complementarity_abs']<=1e-6),scipy_success=scipy_success,stop_reason=reason,exception=exception,callback_iterations=iterations,objective_evaluations=e.objective_evaluations,gradient_evaluations=e.gradient_evaluations,elapsed_optimizer_s=time.perf_counter()-start,elapsed_continuation_s=time.perf_counter()-start,best_feasible=r,best_parameters=q.tolist(),KKT=kkt,gtol_scaled=opt['gtol_scaled'],ftol_scaled=opt['ftol_scaled'],actual_objective_scale=scale,mean_field_lower_bound_T=bound,per_case_constraint=True,objective=opt['objective'],slope_weight=opt['slope_weight'],engine_setup_s=e.setup_s,cache_hits=e.cache_hits,objective_requests=e.requests,practical_termination=exception=='PracticalPlateau',initial=json.loads((ROOT/'results/initial_metrics.json').read_text()),scipy_multipliers=np.asarray(getattr(result,'multipliers',[])).tolist() if result is not None else [],optimizer_returned_polar_parameters=result.x.tolist() if result is not None else None,optimizer_returned_objective=float(result.fun) if result is not None else None,not_global_optimum=True)
 write(ROOT/'results/optimizer_result.json',report)
 if rows:
  with (ROOT/'results/optimizer_history.csv').open('w',newline='') as f:
   w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows({k:json.dumps(v) if isinstance(v,list) else v for k,v in row.items()} for row in rows)
 update_status(stage='constrained_finished',solver_success=report['solver_success'],stop_reason=reason,iteration=iterations,evaluation=e.objective_evaluations,best_feasible_CV_ppm=r['RMS_ppm'],best_feasible_mean_mT=r['mean_B_T']*1000,KKT_projected_gradient=kkt['projected_Lagrangian_gradient_inf'],mean_margin_mT=(r['mean_B_T']-bound)*1000,elapsed_s=report['elapsed_optimizer_s'])
 emit('constrained_finished',solver_success=report['solver_success'],stop_reason=reason,KKT=kkt,iterations=iterations,evaluations=e.objective_evaluations)
if __name__=='__main__':main()
