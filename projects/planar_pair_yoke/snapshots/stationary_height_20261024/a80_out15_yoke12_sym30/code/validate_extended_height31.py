"""Extended10..70mm calibration and31-variable directional verification."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import json,time,traceback
import numpy as np
from height_engine import HeightEngine,emit,update_status
from stationary_fit import StationaryFit
from symmetry import measure_field_symmetry
R=Path(__file__).resolve().parents[1]

def main():
    start=time.perf_counter();e=HeightEngine();e.phase='extended_window_calibration'
    trial=json.loads((R/'config/trial.json').read_text());p=np.array(trial['initial_parameters']);e.state(p,False)
    zseed=trial['initial_z_mm'];heights=sorted(set([float(np.clip(zseed+d,10,70)) for d in [-2,-1,0,1,2]]+[float(z) for z in np.linspace(zseed,70,7)]));variations=[];native=[]
    for radius,knot,degree,dz in [(.8,.5,4,.05),(.4,.5,4,.05),(1.2,.5,4,.05),(.8,.25,4,.05),(.8,.5,6,.05)]:
        f=StationaryFit(radius=radius,knot_step=knot,degree_x=degree,dz=dz,nx=13 if degree==6 else 9)
        v=e.locations.evaluate(e.b,e.mesh,(f.xx,f.zz),e.revision,.001);c,_=f.field_coefficients(v);vals=[]
        for z in heights:
            o=f.evaluate(c,z);b=float(np.linalg.norm(e.b(e.mesh(0,z*.001))))
            vals.append(dict(z_mm=z,gradient_T_per_mm=o['gradient_T_per_mm'].tolist(),B_fit_T=o['B_fit_T'],B_native_T=b,fit_minus_native_T=o['B_fit_T']-b))
        variations.append(dict(radius_mm=radius,knot_mm=knot,x_degree=degree,roots_mm=f.roots(c),values=vals))
    for z in heights:
        for h in [.025,.05,.1,.2]:
            v=e.locations.evaluate(e.b,e.mesh,(np.array([h,-h,0,0]),np.array([z,z,z+h,z-h])),e.revision,.001);m=np.linalg.norm(v,axis=-1)
            native.append(dict(z_mm=z,h_mm=h,gradient_T_per_mm=((m[[0,2]]-m[[1,3]])/(2*h)).tolist()))
    tol=np.array(trial['provisional_physical_gradient_tolerance_T_per_mm'])
    a=np.array([x['gradient_T_per_mm'] for x in variations[0]['values']]);b=np.array([x['gradient_T_per_mm'] for x in variations[3]['values']]);d=np.array([x['gradient_T_per_mm'] for x in native if x['h_mm']==.025])
    discrepancy=np.max(abs(a-d),axis=0);kd=np.max(abs(a-b),axis=0)
    cal=dict(heights_mm=heights,recovery_checks=variations,native_central_differences=native,unchanged_tolerance_T_per_mm=tol.tolist(),max_abs_fit_minus_native_h025_T_per_mm=discrepancy.tolist(),max_abs_knot05_minus025_T_per_mm=kd.tolist(),mesh_h_factor=.65,local_strip_maxh_mm=.143,strip_z_mm=[10,71],ndof=e.fes.ndof,no_tolerance_relaxation=True,initial_support_passed=bool(np.all(discrepancy<tol) and np.all(kd<tol)))
    (R/'results/preoptimization_calibration.json').write_text(json.dumps(cal,indent=2))
    emit('extended_window_calibration_complete',**{k:cal[k] for k in ['initial_support_passed','ndof','max_abs_fit_minus_native_h025_T_per_mm','max_abs_knot05_minus025_T_per_mm']})
    if not cal['initial_support_passed']:raise RuntimeError('Extended-window calibration exceeds unchanged physical tolerance')
    e.phase='constraint_gradient_validation';a=np.arctan2(p[15:],p[:15]);s=np.minimum(np.hypot(p[:15],p[15:]),2.98);yp=np.r_[s*np.cos(a),s*np.sin(a)]
    direction=np.array([.31,-.27,.19,-.23,.17,.29,-.21,.33,.25,-.16,.22,-.28,.26,-.18,.32,-.18,.24,-.32,.26,.12,-.28,.16,-.22,.35,-.31,.21,-.19,.29,-.23,.17,.37]);direction/=np.linalg.norm(direction)
    transform=np.zeros((31,31));transform[:15,:15]=np.diag(-s*np.sin(a));transform[:15,15:30]=np.diag(np.cos(a));transform[15:30,:15]=np.diag(s*np.cos(a));transform[15:30,15:30]=np.diag(np.sin(a));transform[30,30]=1
    def polar(v):return np.r_[v[15:30]*np.cos(v[:15]),v[15:30]*np.sin(v[:15]),v[30]]
    base={}
    for z in [zseed,69.]:
        y=np.r_[yp,z/10];g,j,record=e.evaluate31(y,True);base[z]=(y,g,j,record)
    checks=[];tails={}
    for mode in ['cartesian31','physical_angle_strength31']:
        for h in [.004,.002]:
            for z in [zseed,69.]:
                y,g,j,record=base[z];v=np.r_[a,s,z/10]
                plus=y+h*direction if mode=='cartesian31' else polar(v+h*direction);minus=y-h*direction if mode=='cartesian31' else polar(v-h*direction)
                exact=j@direction if mode=='cartesian31' else j@transform@direction
                gp,_,_=e.evaluate31(plus,False);gm,_,_=e.evaluate31(minus,False);fd=(gp-gm)/(2*h)
                check=dict(mode=mode,z_mm=z,step=h,relative_error=float(np.linalg.norm(fd-exact)/np.linalg.norm(exact)),component_absolute_error_T_per_mm=abs(fd-exact).tolist(),absolute_error_T_per_mm=float(np.linalg.norm(fd-exact)),implicit=exact.tolist(),finite_difference=fd.tolist())
                checks.append(check);tails.setdefault((mode,z),[]).append(float(np.linalg.norm(gp-g-h*exact)));emit('constraint_direction_check',**check)
                (R/'results/gradient_validation.json').write_text(json.dumps(dict(complete=False,checks=checks),indent=2))
    rates=[dict(mode=k[0],z_mm=k[1],Taylor_order=float(np.log2(v[0]/v[1])),remainders=v) for k,v in tails.items()]
    passed=max(x['relative_error'] for x in checks)<2e-4 and all(1.7<x['Taylor_order']<2.3 for x in rates)
    result=dict(complete=True,passed=passed,checks=checks,Taylor=rates,method='30 reduced LR-pair tangents, each includes both mirror magnets with signs; analytic height derivative; polar chain separately checked',last_perturbed_validation_state_field_symmetry=measure_field_symmetry(e,zseed),elapsed_s=time.perf_counter()-start,nonlinear_solve_count=e.state_solve_calls,calibration_passed=cal['initial_support_passed'],validation_states='Interior source strengths capped2.98 for two-sided FD, actual seed unchanged')
    (R/'results/gradient_validation.json').write_text(json.dumps(result,indent=2));update_status(stage='gradient_validation_passed' if passed else 'gradient_validation_failed',gradient_validation=result)
    emit('gradient_validation_complete',passed=passed,max_relative_error=max(x['relative_error'] for x in checks),Taylor=rates,elapsed_s=result['elapsed_s'])
    if not passed:raise RuntimeError('Extended-window constraint Jacobian validation failed')
if __name__=='__main__':
    try:main()
    except BaseException:(R/'logs/gradient_failure.txt').write_text(traceback.format_exc());raise
