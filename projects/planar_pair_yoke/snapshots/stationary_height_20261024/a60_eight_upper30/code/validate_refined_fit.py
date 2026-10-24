import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import json,time
import numpy as np
from height_engine import HeightEngine,emit,update_status
from stationary_fit import StationaryFit
R=Path(__file__).resolve().parents[1]
def main():
    start=time.perf_counter();e=HeightEngine();e.phase='refined_recovery_validation';t=json.loads((R/'config/trial.json').read_text());p=np.array(t['initial_parameters']);q=e.state(p,False)
    values=[]
    for k in [1.,.5,.25]:
        f=StationaryFit(knot_step=k);v=e.locations.evaluate(e.b,e.mesh,(f.xx,f.zz),e.revision,.001);c,_=f.field_coefficients(v);o=f.evaluate(c,30.);values.append(dict(knot_step_mm=k,gradient_T_per_mm=o['gradient_T_per_mm'].tolist(),root_mm=f.roots(c),B_fit_T=o['B_fit_T']))
    # Verify an interior point to permit two-sided height and strength perturbations.
    aa=np.arctan2(p[8:],p[:8]);ss=np.minimum(np.hypot(p[:8],p[8:]),2.98);y=np.r_[ss*np.cos(aa),ss*np.sin(aa),2.99]
    g,j,b=e.evaluate17(y,True);d=np.array([.31,-.27,.19,-.23,.17,.29,-.21,.33,-.18,.24,-.32,.26,.12,-.28,.16,-.22,.37]);d/=np.linalg.norm(d);exact=j@d;checks=[];rem=[]
    for h in [.004,.002]:
        gp,_,_=e.evaluate17(y+h*d,False);gm,_,_=e.evaluate17(y-h*d,False);fd=(gp-gm)/(2*h)
        c=dict(step=h,relative_error=float(np.linalg.norm(fd-exact)/np.linalg.norm(exact)),absolute_error_T_per_mm=float(np.linalg.norm(fd-exact)),implicit=exact.tolist(),finite_difference=fd.tolist());checks.append(c);rem.append(float(np.linalg.norm(gp-g-h*exact)));emit('refined_fit_direction_check',**c)
    rate=float(np.log2(rem[0]/rem[1]));passed=max(c['relative_error'] for c in checks)<2e-4 and and1_7(rate)
    result=dict(complete=True,passed=passed,checks=checks,Taylor=[dict(mode='refined_fit_cartesian17',Taylor_order=rate)],fit_comparison=values,elapsed_s=time.perf_counter()-start,nonlinear_solve_count=e.state_solve_calls,previous_physical_angle_strength_verification='prior_recovery_knot1/results/gradient_validation.json')
    (R/'results/gradient_validation.json').write_text(json.dumps(result,indent=2));emit('refined_fit_verification_complete',**result)
    if not passed:raise RuntimeError('Refined fit derivative validation failed')
def and1_7(rate):return 1.7<rate<2.3
if __name__=='__main__':main()
