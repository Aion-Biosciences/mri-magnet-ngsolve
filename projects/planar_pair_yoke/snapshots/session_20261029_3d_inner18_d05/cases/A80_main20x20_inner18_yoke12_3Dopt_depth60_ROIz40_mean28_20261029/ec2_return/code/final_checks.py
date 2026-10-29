"""Independent cold, p5 accuracy and expanded-boundary checks; same physical design."""
import json,math,time,traceback
import numpy as np
from run_optimize import Search,R,save,utc
from design3d import valid
s=Search()
def restoration_fractions(current_mean, target_mean, initial_mean):
 # Secant prediction only chooses the first trial; every trial still needs a
 # converged FEM field and exact geometry check. It does not interpolate a field.
 if initial_mean>current_mean:
  first=min(1.,max(.005,1.1*(target_mean-current_mean)/(initial_mean-current_mean)))
  return sorted(set(min(1.,first*m) for m in [1.,1.5,2.,4.,8.,16.,32.,256.]))
 return [.005,.01,.02,.04,.08,.16,.32,.64,1.]
try:
 raw=json.loads((R/'results/selected_candidate.json').read_text());selected=raw;xraw=np.asarray(raw['angles10_rad']);restoration=[]
 # This is a documented numerical validation margin, NOT a new physical constraint.
 if raw['mean_mT']<28.10:
  for fraction in restoration_fractions(raw['mean_mT'],28.10,s.initial['mean_mT']):
   x=(1-fraction)*xraw+fraction*s.x0
   if not valid(s.template,x):continue
   candidate=s.evaluate(x,'margin_restore')
   restoration.append(dict(fraction_to_initial=fraction,mean_mT=candidate['mean_mT'],weighted_RMS_ppm=candidate['weighted_RMS_ppm'],angle_change_deg=np.rad2deg(x-xraw).tolist()))
   if candidate['mean_mT']>=28.10 and candidate['J']<=s.initial['J']:selected=candidate;break
  else:raise RuntimeError('Unable to establish validation margin along feasible path; physical 28mT floor unchanged')
 checks=None
 for attempt in range(3):
  x=np.array(selected['angles10_rad']);s.emit('independent_final_checks',validation_attempt=attempt,adopted_mean_mT=selected['mean_mT'],adopted_weighted_RMS_ppm=selected['weighted_RMS_ppm'])
  settings={'cold':{'order':4,'scale':1.3,'extent':480.},'p5':{'order':5,'scale':1.3,'extent':480.},'outer':{'order':4,'scale':1.3,'extent':960.}}
  jobs={n:s.pool.submit(s.evaluate,x,'check_'+n+str(attempt),v) for n,v in settings.items()};checks={n:f.result() for n,f in jobs.items()}
  if all(r['mean_mT']>=28. and r['nonlinear_residual']<1e-12 for r in checks.values()):break
  delta=max(0.,28.-min(r['mean_mT'] for r in checks.values()))+.10
  target=selected['mean_mT']+delta
  for fraction in restoration_fractions(selected['mean_mT'],target,s.initial['mean_mT']):
   y=(1-fraction)*x+fraction*s.x0
   if not valid(s.template,y):continue
   c=s.evaluate(y,'validation_restore')
   restoration.append(dict(reason='independent validation mean below28mT',fraction_to_initial=fraction,target_base_mean_mT=target,mean_mT=c['mean_mT'],angle_change_deg=np.rad2deg(y-xraw).tolist()))
   if c['mean_mT']>=target:selected=c;break
  else:raise RuntimeError('Validation failed mean floor and restoration failed; do not declare verified')
 else:raise RuntimeError('Validation restoration attempts exhausted')
 assert checks and all(r['mean_mT']>=28. for r in checks.values())
 out=dict(utc=utc(),raw_optimizer_endpoint=raw,adopted_design=selected,independent_checks=checks,validation_margin_restoration=restoration,angle_change_from_raw_deg=np.rad2deg(np.array(selected['angles10_rad'])-xraw).tolist(),physical_mean_floor_mT=28.,all_mean_constraints_passed=True,reference_for_final_plot='p5',reference=checks['p5'],strict_KKT_certified=False)
 save(R/'results/final_validation.json',out);s.emit('independent_verification_complete',verified_mean_mT=checks['p5']['mean_mT'],verified_weighted_RMS_ppm=checks['p5']['weighted_RMS_ppm'])
except BaseException as e:
 save(R/'results/validation_failure.json',dict(utc=utc(),error=repr(e),traceback=traceback.format_exc()));s.emit('validation_failed',error=repr(e));raise
finally:s.close()
