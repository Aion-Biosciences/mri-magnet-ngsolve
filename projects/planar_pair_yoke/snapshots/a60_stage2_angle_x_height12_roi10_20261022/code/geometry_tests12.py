"""Light geometry/coordinate checks; no mesh, field solve or optimizer."""
import itertools,json,time
import numpy as np
from design_coordinates import physical_initial,from_physical,to_physical,to_physical_jacobian,separation_x,physical_enclosure
from case_spec import read_case,layout,square,polygon_distance
from telemetry import ROOT,atomic_json,emit,status

def main():
    c=read_case();rng=np.random.default_rng(12022);start=time.perf_counter();p=physical_initial();y=from_physical(p)
    assert np.max(abs(to_physical(y)-p))<1e-14
    ys=[]
    for angles in ([0,0,0,0],[45,45,45,45],[90,-90,90,-90],[44.999,-45.001,135.001,-134.999]):
        for bits in itertools.product((0.,1.),repeat=8):ys.append(np.r_[np.deg2rad(angles)/c['design']['angle_scale_rad'],bits])
    ys += [np.r_[rng.uniform(-np.pi,np.pi,4)/c['design']['angle_scale_rad'],rng.uniform(0,1,8)] for _ in range(1000)]
    gaps=[]
    for yy in ys:
        pp=to_physical(yy);q=layout(c,np.rad2deg(pp[:4]),pp[4:8]*1000,pp[8:]*1000);gaps.append(q['minimum_clearance_mm'])
    # Explicit invalid designs are rejected BEFORE geometry/FEM construction.
    invalid=[]
    for angles,z,x in [([45,0,0,45],[5]*4,[-17.3,-7.1667,7.1667,17.3]),([45]*4,[5]*4,[-40/3,-55/6,55/6,40/3]),([45]*4,[3]*4,[-15.333333,-7.166666,7.166666,15.333333])]:
        try:layout(c,angles,z,x)
        except ValueError as ex:invalid.append(str(ex))
        else:raise AssertionError('Deliberately colliding geometry accepted')
    # Dual Jacobian: interior, active x/main boundary vicinity and active pair coupling.
    jac_errors=[];jac_refinement=[]
    probes=[y,np.r_[np.deg2rad([44,32,-32,-44])/c['design']['angle_scale_rad'],[.01,.3,.8,.02,.01,.01,.99,.99]],np.r_[np.deg2rad([45,45,45,45])/c['design']['angle_scale_rad'],[.5]*4,[.99,.01,.99,.01]]]
    for yy in probes:
        _,jac=to_physical_jacobian(yy)
        for h in (1e-6,1e-7,1e-8):
            errs=[]
            for j in range(12):
                e=np.eye(12)[j]*h;fd=(to_physical(yy+e)-to_physical(yy-e))/(2*h);errs.append(float(np.max(abs(fd-jac[:,j]))))
            jac_refinement.append(dict(y=yy.tolist(),step=h,max_abs_error=max(errs)))
            if max(errs)<2e-8:break
        jac_errors.extend(errs)
    assert max(jac_errors)<2e-8,jac_errors
    # Compare support threshold to exact square-distance bisection, measuring conservatism.
    conserv=[]
    for _ in range(150):
        ta,tb=rng.uniform(-np.pi,np.pi,2);za,zb=rng.uniform(3,7,2);D=float(separation_x(ta,tb,za,zb,5,3,c));a=square(0,za,5,np.rad2deg(ta));lo=0.;hi=8.
        for it in range(40):
            mid=(lo+hi)/2;b=square(mid,zb,3,np.rad2deg(tb))
            if polygon_distance(a,b)>=.02:hi=mid
            else:lo=mid
        conserv.append(D-hi);assert polygon_distance(a,square(D,zb,3,np.rad2deg(tb)))>=.02-1e-9
    # Basic interval enclosure through the same physical mapping.
    bounds=[(a-.001,a+.001) for a in y];enc=physical_enclosure(bounds)
    for _ in range(100):
        yy=np.array([rng.uniform(a,b) for a,b in bounds]);pp=to_physical(yy)
        assert all(a.lo-1e-12<=v<=a.hi+1e-12 for a,v in zip(enc,pp))
    r=dict(passed=True,sampled_parameterizations=len(ys),minimum_actual_clearance_mm=min(gaps),rejected_invalid_examples=invalid,max_coordinate_Jacobian_abs_error=max(jac_errors),coordinate_Jacobian_refinement=jac_refinement,support_conservatism_mm_min=min(conserv),support_conservatism_mm_max=max(conserv),conservatism_samples=len(conserv),interval_random_samples=100,initial_inverse_error=float(np.max(abs(to_physical(y)-p))),elapsed_s=time.perf_counter()-start,prior_fixed_x_envelope_not_reused=True)
    atomic_json(ROOT/'validation/geometry12.json',r);emit('geometry12_passed',**r);status(stage='geometry_validated_initial_FEM_pending',optimization_started=False)
if __name__=='__main__':
    try:main()
    except BaseException:
        import traceback
        (ROOT/'logs'/('geometry12_failure_'+str(time.time_ns())+'.log')).write_text(traceback.format_exc(),encoding='utf-8');raise
