import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import json,time,traceback
import numpy as np
from telemetry import ROOT,atomic_json,emit,status,utc
from case_spec import read_case,layout
from design_coordinates import physical_initial,from_physical,to_physical,chain_gradient,lower_height
from shape_adjoint import ShapeEvaluator

def main():
    if (ROOT/'results/initial8.json').exists():raise RuntimeError('Initial8 already completed; do not duplicate')
    cfg=read_case();rng=np.random.default_rng(16022);gtest=[]
    for j in range(204):
        theta=np.array([0.,45.,90.,135.])*np.pi/180 if j<4 else rng.uniform(-np.pi,np.pi,4)
        u=np.full(4,j%2,dtype=float) if j<4 else rng.uniform(0,1,4)
        y=np.r_[theta/cfg['design']['angle_scale_rad'],u];p=to_physical(y);plan=layout(cfg,np.rad2deg(p[:4]),p[4:]*1000)
        assert np.all(p[4:]>=.003-1e-12) and np.all(p[4:]<=.007+1e-12)
        gtest.append(min(plan['actual_yoke_gaps_mm']))
    p=physical_initial();y=from_physical(p);assert np.max(abs(to_physical(y)-p))<1e-14
    # Pure coordinate Jacobian verification, including angle/height coupling near a yoke constraint.
    checks=[]
    for t in (p[:4],np.deg2rad([44.,32.,-32.,-44.])):
        y0=np.r_[t/cfg['design']['angle_scale_rad'],[.01,.3,.8,.02]];g=rng.normal(size=8);analytic=chain_gradient(y0,g)
        for i in range(8):
            e=np.eye(8)[i]*1e-5;fd=float(g@(to_physical(y0+e)-to_physical(y0-e))/(2e-5));checks.append(abs(fd-analytic[i]))
    assert max(checks)<1e-9
    atomic_json(ROOT/'validation/geometry_parameterization.json',dict(passed=True,samples=204,min_gap_mm=min(gtest),chain_max_abs=max(checks),outer_main_all_angle_min_mm=20-46/3-5/np.sqrt(2),adjacent_moving_all_height_angle_min_mm=49/6-8/np.sqrt(2),ROI_all_height_angle_min_mm=17-7-5/np.sqrt(2),note='Actual rotated polygons checked; smooth angle-dependent floor, no all-angle blanket height cutoff.'))
    started=time.perf_counter();status(stage='initial_harmonic_map',optimization_started=False,optimizer_iterations=0)
    ev=ShapeEvaluator(ROOT/'reference/initial_mesh.vol',ROOT/'reference/initial_solution.sol',p)
    old=json.loads((ROOT/'reference/initial_result.json').read_text());J,m,v=ev.metrics()
    assert abs(m['RMS_ppm']-old['RMS_ppm'])<1e-5
    J,_,r=ev.evaluate(p,'initial8_reproduction',want_gradient=False)
    ev.save_checkpoint('reference_state',r);atomic_json(ROOT/'results/initial8.json',dict(**r,source_RMS_ppm=old['RMS_ppm'],reproduction_delta_ppm=r['RMS_ppm']-old['RMS_ppm'],preparation_elapsed_s=time.perf_counter()-started))
    emit('initial8_metrics',RMS_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,center_mT=r['center_Bmag_T']*1000,timing=r['timing_s'],map_setup_s=ev.map_setup_s)
    t=time.perf_counter();g,gt,partials=ev.gradient(tangents=True)
    assert gt['adjoint_and_tangent_max_abs']<1e-9
    r['gradient_per_rad_then_m']=g.tolist();r['gradient_timing_s']=gt;ev.last=r;ev.save_checkpoint('reference_adjoint',r)
    atomic_json(ROOT/'validation/initial_adjoint8.json',dict(utc=utc(),gradient=g.tolist(),timing=gt,elapsed_s=time.perf_counter()-t,passed_tangent_identity=True))
    emit('initial_adjoint8_complete',gradient=g.tolist(),timing=gt)
    status(stage='initial8_complete_gradient_FD_pending',RMS_ppm=r['RMS_ppm'],mean_B_T=r['mean_B_T'],optimization_started=False,optimizer_iterations=0)
if __name__=='__main__':
    try:main()
    except BaseException as ex:
        (ROOT/'logs'/('initial8_failure_'+str(time.time_ns())+'.log')).write_text(traceback.format_exc(),encoding='utf-8');status(stage='initial8_failed',error=str(ex));raise
