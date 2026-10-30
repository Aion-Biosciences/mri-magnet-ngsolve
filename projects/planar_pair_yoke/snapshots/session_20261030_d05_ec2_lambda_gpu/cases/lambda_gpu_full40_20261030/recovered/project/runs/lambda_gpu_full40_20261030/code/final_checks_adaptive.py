"""Independent verification with minimal exact-geometry numerical margin if needed."""
import json,math,time,traceback
import numpy as np
from scipy.optimize import minimize
from run_optimize_cpu import Search,R,save,utc
from design3d import valid,constraints,constraint_jac,LO,HI
s=Search()
def projection(source,target_mT):
 x=np.array(source['angles10_rad']);g=json.loads((R/'results/last_gradient.json').read_text(encoding='utf8'));gm=np.array(g['gradient_mean_T_per_rad']);step=math.pi/180
 def con(q):return np.r_[constraints(s.template,x+step*q)-1e-5,(source['mean_mT']+1000*gm@(step*q)-target_mT)]
 def cj(q):return np.vstack([constraint_jac(s.template,x+step*q)*step,1000*gm*step])
 bounds=[(-1.,1.)]*9+[(max(-1.,(LO-x[-1])/step),min(1.,(HI-x[-1])/step))]
 r=minimize(lambda q:.5*q@q,np.zeros(10),jac=lambda q:q,method='SLSQP',bounds=bounds,constraints=[dict(type='ineq',fun=con,jac=cj)],options=dict(ftol=1e-12,maxiter=200))
 y=x+step*r.x
 assert r.success and valid(s.template,y) and con(r.x).min()>-1e-7, 'Small angular margin projection failed; manual diagnosis required'
 return y,dict(method='minimum angular norm, linear mean prediction, exact polygon constraints; fresh FEM must verify actual field',target_mean_mT=target_mT,angle_change_deg=r.x.tolist(),predicted_mean_mT=source['mean_mT']+1000*gm@(y-x),minimum_gap_mm=float(constraints(s.template,y).min()+.5),gradient_source_x_rad=g['x_rad'])
try:
 raw=json.loads((R/'results/selected_candidate.json').read_text(encoding='utf8'));selected=raw;x=np.array(raw['angles10_rad']);restoration=[]
 if raw['mean_mT']<28.12:
  x,rec=projection(raw,28.12);restoration.append(rec)
 settings={'cold':{'order':4,'scale':1.3,'extent':480.},'p5':{'order':5,'scale':1.3,'extent':480.},'outer':{'order':4,'scale':1.3,'extent':960.}}
 start=time.monotonic()
 for attempt in range(3):
  s.emit('independent_final_checks',validation_attempt=attempt,angular_correction_from_raw_deg=np.rad2deg(x-np.array(raw['angles10_rad'])).tolist())
  jobs={n:s.pool.submit(s.evaluate,x,f'final_{n}_{attempt}',v) for n,v in settings.items()};checks={n:f.result() for n,f in jobs.items()}
  save(R/f'validation/independent_attempt_{attempt}.json',checks)
  if all(r['mean_mT']>=28 and r['minimum_gap_mm']>=.5-1e-8 and r['nonlinear_residual']<1e-12 for r in checks.values()):break
  selected=checks['cold'];target=selected['mean_mT']+28.12-min(r['mean_mT'] for r in checks.values());x,rec=projection(selected,target);restoration.append(rec)
 else:raise RuntimeError('Independent mean constraint verification failed; do not adopt')
 selected=checks['cold'];assert selected['J']<=s.initial['J']
 out=dict(utc=utc(),raw_optimizer_endpoint=raw,adopted_design=selected,independent_checks=checks,validation_margin_restoration=restoration,angle_change_from_raw_deg=np.rad2deg(x-np.array(raw['angles10_rad'])).tolist(),physical_mean_floor_mT=28.,all_mean_constraints_passed=True,reference_for_final_plot='p5',reference=checks['p5'],strict_KKT_certified=False,parallel_check_wall_s=time.monotonic()-start,concurrency=f"{min(3,int(s.spec.get('maximum_concurrent_workers',6)))} separate workers, {s.spec.get('worker_threads',16)} NGSolve threads each, BLAS1")
 save(R/'results/final_validation.json',out);s.emit('independent_verification_complete',verified_mean_mT=checks['p5']['mean_mT'],verified_weighted_RMS_ppm=checks['p5']['weighted_RMS_ppm'])
except BaseException as e:
 save(R/'results/validation_failure.json',dict(utc=utc(),error=repr(e),traceback=traceback.format_exc()));s.emit('validation_failed',error=repr(e));raise
finally:s.close()
