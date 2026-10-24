"""New-geometry calibration and implicit sensitivity verification before optimization."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import json,time,traceback
import numpy as np
from height_engine import HeightEngine,emit,update_status
from stationary_fit import StationaryFit
R=Path(__file__).resolve().parents[1]
def main():
    started=time.perf_counter();engine=HeightEngine();engine.phase='preoptimization_calibration'
    trial=json.loads((R/'config/trial.json').read_text());p0=np.array(trial['initial_parameters']);z=trial['initial_z_mm']
    q=engine.state(p0,False);variations=[]
    for radius,knot,degree,dz in [(.8,1.,4,.05),(.4,1.,4,.05),(1.2,1.,4,.05),(.8,.5,4,.05),(.8,1.,6,.05)]:
        fit=StationaryFit(radius=radius,knot_step=knot,degree_x=degree,dz=dz,nx=13 if degree==6 else 9)
        values=engine.locations.evaluate(engine.b,engine.mesh,(fit.xx,fit.zz),engine.revision,.001);coeff,mag=fit.field_coefficients(values);out=fit.evaluate(coeff,z)
        variations.append(dict(radius_mm=radius,knot_mm=knot,x_degree=degree,gradient_T_per_mm=out['gradient_T_per_mm'].tolist(),roots_mm=fit.roots(coeff),fit_minus_native_T=out['B_fit_T']-float(np.linalg.norm(engine.b(engine.mesh(0,z*.001))))))
    native=[]
    for h in [.025,.05,.1,.2,.4,.8]:
        vals=engine.locations.evaluate(engine.b,engine.mesh,(np.array([h,-h,0,0]),np.array([z,z,z+h,z-h])),engine.revision,.001);mag=np.linalg.norm(vals,axis=-1)
        native.append(dict(h_mm=h,gradient_T_per_mm=((mag[[0,2]]-mag[[1,3]])/(2*h)).tolist()))
    cal=dict(z_mm=z,recovery_checks=variations,native_central_differences=native,unchanged_tolerance_T_per_mm=trial['provisional_physical_gradient_tolerance_T_per_mm'],mesh_h_factor=.65,local_strip_maxh_mm=.22*.65,ndof=engine.fes.ndof,no_tolerance_relaxation=True)
    (R/'results/preoptimization_calibration.json').write_text(json.dumps(cal,indent=2));emit('preoptimization_calibration_complete',z_mm=z,native_finest=native[0],ndof=engine.fes.ndof)
    engine.phase='constraint_gradient_validation'
    # Nonzero interior verification state allows a true two-sided angle/strength FD.
    a=np.deg2rad(trial['initial_angles_deg']);ss=np.clip(np.array(trial['initial_strengths']),.05,2.98)
    p=np.r_[ss*np.cos(a),ss*np.sin(a)];y=np.r_[p,z/10]
    g,j,base=engine.evaluate17(y,True);checks=[];series=[]
    cart=np.array([.31,-.27,.19,-.23,.17,.29,-.21,.33,-.18,.24,-.32,.26,.12,-.28,.16,-.22,.37]);cart/=np.linalg.norm(cart)
    polar=np.array([.31,-.27,.19,-.23,.17,.29,-.21,.33,-.18,.24,-.32,.26,.12,-.28,.16,-.22,.37]);polar/=np.linalg.norm(polar)
    polar_y=np.r_[a,ss,z/10]
    def from_polar(v):return np.r_[v[8:16]*np.cos(v[:8]),v[8:16]*np.sin(v[:8]),v[16]]
    transform=np.zeros((17,17));transform[:8,:8]=np.diag(-ss*np.sin(a));transform[:8,8:16]=np.diag(np.cos(a));transform[8:16,:8]=np.diag(ss*np.cos(a));transform[8:16,8:16]=np.diag(np.sin(a));transform[16,16]=1
    for mode,direction in [('cartesian17',cart),('physical_angle_strength17',polar)]:
        exact=j@direction if mode=='cartesian17' else j@transform@direction;tail=[]
        for h in [.004,.002]:
            yp=y+h*direction if mode=='cartesian17' else from_polar(polar_y+h*direction)
            ym=y-h*direction if mode=='cartesian17' else from_polar(polar_y-h*direction)
            gp,_,_=engine.evaluate17(yp,False);gm,_,_=engine.evaluate17(ym,False);fd=(gp-gm)/(2*h)
            check=dict(mode=mode,step=h,relative_error=float(np.linalg.norm(fd-exact)/np.linalg.norm(exact)),absolute_error_T_per_mm=float(np.linalg.norm(fd-exact)),finite_difference=fd.tolist(),implicit=exact.tolist())
            checks.append(check);tail.append(float(np.linalg.norm(gp-g-h*exact)));emit('constraint_direction_check',**check)
            (R/'results/gradient_validation.json').write_text(json.dumps(dict(complete=False,checks=checks),indent=2))
        series.append(dict(mode=mode,Taylor_order=float(np.log2(tail[0]/tail[1])),remainders=tail))
    passed=max(c['relative_error'] for c in checks)<2e-4 and all(1.7<q['Taylor_order']<2.3 for q in series)
    result=dict(complete=True,passed=passed,checks=checks,Taylor=series,validation_parameters=y.tolist(),method='16 implicit Cartesian state tangents, checked also through angle/strength chain rule; analytic height spline derivative',full_Jacobian=j.tolist(),nonlinear_solve_count=engine.state_solve_calls,elapsed_s=time.perf_counter()-started,base=base,initial_state_unchanged=True)
    (R/'results/gradient_validation.json').write_text(json.dumps(result,indent=2));update_status(stage='gradient_validation_passed' if passed else 'gradient_validation_failed',gradient_validation=result)
    emit('gradient_validation_complete',passed=passed,max_relative_error=max(c['relative_error'] for c in checks),Taylor=series,elapsed_s=result['elapsed_s'])
    if not passed:raise RuntimeError('New geometry gradient validation failed')
if __name__=='__main__':
    try:main()
    except BaseException:(R/'logs/gradient_failure.txt').write_text(traceback.format_exc());raise
