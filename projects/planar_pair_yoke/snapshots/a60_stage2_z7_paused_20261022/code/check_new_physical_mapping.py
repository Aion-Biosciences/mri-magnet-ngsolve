"""New-height rigid-map identities and one independent fresh-mesh comparison."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import json,time
import numpy as np
from shape_adjoint import ShapeEvaluator
from evaluate_stage2 import evaluate
from telemetry import ROOT,emit,atomic_json,status
def main():
    assert json.loads((ROOT/'validation/shape_gradient_validation.json').read_text())['passed']
    started=time.perf_counter();ev=ShapeEvaluator(ROOT/'reference/initial_mesh.vol',ROOT/'reference/initial_solution.sol');base=ev.base.copy()
    delta=np.deg2rad([2.,-1.7,1.4,-2.5]);quality=ev.set_theta(base+delta);mapping=[]
    z=ev.config['geometry_mm']['inner_center_z']*.001
    for i,x in enumerate(ev.config['geometry_mm']['inner_centers_x_mm']):
        F=np.asarray(ev.F(ev.mesh(x*.001,z))).reshape(2,2);c,s=np.cos(delta[i]),np.sin(delta[i]);rot=np.array([[c,-s],[s,c]])
        error=float(np.max(abs(F-rot)));assert error<2e-14
        mapping.append(dict(magnet=i,rotation_matrix_max_abs_error=error,det=float(np.linalg.det(F))))
    for x,z in [(0,.018),(-.025,.005),(.025,.005),(0,-.002),(.5,.5)]:
        F=np.asarray(ev.F(ev.mesh(x,z))).reshape(2,2);assert np.max(abs(F-np.eye(2)))==0
    d=np.array([.37,-.51,.29,.71]);d/=np.linalg.norm(d);theta=base+np.deg2rad(.2)*d
    records=[json.loads(p.read_text()) for p in (ROOT/'results').glob('evaluation_record_*.json')]
    fixed=next(q for q in records if q['label']=='check_mixed_0.2_1')
    assert np.max(abs(theta-np.asarray(fixed['angles_rad'])))<1e-14
    del ev
    status(stage='fresh_remesh_comparison',new_geometry=True)
    native=evaluate(theta,'independent_remesh_mixed_plus')
    difference=native['RMS_ppm']-fixed['RMS_ppm'];passed=abs(difference)<max(2.,.0005*fixed['RMS_ppm'])
    result=dict(passed=passed,exact_rigid_rotation_checks=mapping,quality=quality,
        pairs=[dict(sign=1,fresh_remesh=native,fixed_connectivity=fixed,delta_RMS_ppm=difference,
            delta_mean_T=native['mean_B_T']-fixed['mean_B_T'])],
        fresh_remesh_FD=None,relative_gradient_difference=None,
        interpretation='One fresh mesh at the same mixed-angle trial checks physical mapping; derivative accuracy comes from new same-connectivity mixed FD/Taylor and all four residual-AD checks. Prior full component validation retained separately.',
        elapsed_s=time.perf_counter()-started)
    atomic_json(ROOT/'validation/physical_mapping_and_remesh.json',result);assert passed,result
    emit('physical_mapping_and_remesh_passed',delta_RMS_ppm=difference,elapsed_s=result['elapsed_s'])
if __name__=='__main__':main()
