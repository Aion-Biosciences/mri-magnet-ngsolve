import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import json,time,traceback
import numpy as np
from height_engine import HeightEngine,emit,update_status
R=Path(__file__).resolve().parents[1]


def main():
    started=time.perf_counter();engine=HeightEngine();engine.phase='constraint_gradient_validation'
    trial=json.loads((R/'config/trial.json').read_text());p=np.array(trial['initial_parameters']);p[4]-=.01
    z=14.32018564792691;y=np.r_[p,z/10]
    g,j,base=engine.evaluate9(y,True)
    direction=np.array([.31,-.27,.19,-.23,-.21,.33,-.29,.17,.37]);direction/=np.linalg.norm(direction)
    exact=j@direction;checks=[];taylor=[]
    for h in [.004,.002]:
        gp,_,rp=engine.evaluate9(y+h*direction,False);gm,_,rm=engine.evaluate9(y-h*direction,False)
        fd=(gp-gm)/(2*h);error=np.linalg.norm(fd-exact)/np.linalg.norm(exact)
        checks.append(dict(step=h,implicit=exact.tolist(),finite_difference=fd.tolist(),relative_error=float(error),absolute_error_T_per_mm=float(np.linalg.norm(fd-exact))))
        taylor.append(dict(step=h,remainder_T_per_mm=float(np.linalg.norm(gp-g-h*exact))))
        emit('constraint_direction_check',**checks[-1])
        (R/'results/gradient_validation.json').write_text(json.dumps(dict(complete=False,checks=checks,taylor=taylor),indent=2),encoding='utf-8')
    rate=float(np.log(taylor[0]['remainder_T_per_mm']/taylor[1]['remainder_T_per_mm'])/np.log(2))
    q=engine.state(y[:8],True);height=[]
    for h in [.01,.005,.0025]:
        gp=engine.fit.evaluate(q['coeff'],z+h)['gradient_T_per_mm'];gm=engine.fit.evaluate(q['coeff'],z-h)['gradient_T_per_mm']
        fd=(gp-gm)/(2*h);exact_z=j[:,8]/10
        height.append(dict(h_mm=h,absolute_error=float(np.linalg.norm(fd-exact_z)),relative_error=float(np.linalg.norm(fd-exact_z)/np.linalg.norm(exact_z))))
    passed=max(c['relative_error'] for c in checks)<2e-4 and 1.7<rate<2.3 and height[-1]['relative_error']<1e-4
    result=dict(complete=True,passed=passed,method='eight implicit tangent fields + linear recovery + analytic z-spline differentiation',
        checks=checks,Taylor_order=rate,taylor=taylor,height_jacobian=height,full_Jacobian_T_per_mm_per_scaled_variable=j.tolist(),
        validation_parameters=y.tolist(),height_scaling_mm=10.,original_initial_parameters_unchanged=True,
        componentwise_FEM_difference_checks=False,representative_all_nine_component_direction=True,
        nonlinear_solve_count=engine.state_solve_calls,elapsed_s=time.perf_counter()-started,base=base)
    (R/'results/gradient_validation.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    update_status(stage='gradient_validation_passed' if passed else 'gradient_validation_failed',gradient_validation=result)
    emit('gradient_validation_complete',passed=passed,Taylor_order=rate,max_relative_error=max(c['relative_error'] for c in checks),elapsed_s=result['elapsed_s'])
    if not passed:raise RuntimeError('Gradient validation did not pass; optimization remains blocked')


if __name__=='__main__':
    try:main()
    except BaseException:
        (R/'logs/gradient_failure.txt').write_text(traceback.format_exc(),encoding='utf-8');raise
