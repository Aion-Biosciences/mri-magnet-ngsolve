"""Independent geometric identities and a fresh-remesh comparison, after AD checks."""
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
    delta=np.deg2rad([2.,-1.7,1.4,-2.5]);q=ev.set_theta(base+delta);mapping=[]
    for i,x in enumerate(ev.config['geometry_mm']['inner_centers_x_mm']):
        F=np.asarray(ev.F(ev.mesh(x*.001,ev.config['geometry_mm']['inner_center_z']*.001))).reshape(2,2);c,s=np.cos(delta[i]),np.sin(delta[i]);R=np.array([[c,-s],[s,c]])
        err=float(np.max(abs(F-R)));assert err<2e-14;mapping.append(dict(magnet=i,rotation_matrix_max_abs_error=err,det=float(np.linalg.det(F))))
    for x,z in [(0,.018),(-.025,.005),(.025,.005),(0,-.002),(.5,.5)]:
        F=np.asarray(ev.F(ev.mesh(x,z))).reshape(2,2);assert np.max(abs(F-np.eye(2)))==0
    records={}
    for p in (ROOT/'results').glob('evaluation_record_*.json'):
        r=json.loads(p.read_text());records[r['label']]=r
    del ev
    (ROOT/'evaluations').mkdir(exist_ok=True);pair=[];h=np.deg2rad(.2)
    for sign,label in [(1,'plus'),(-1,'minus')]:
        theta=base.copy();theta[0]+=sign*h;status(stage='fresh_remesh_comparison',direction='angle0',sign=sign)
        native=evaluate(theta,'independent_remesh_angle0_'+label)
        fixed=records[f'check_angle0_0.2_{sign}'];difference=native['RMS_ppm']-fixed['RMS_ppm']
        pair.append(dict(sign=sign,fresh_remesh=native,fixed_connectivity=fixed,delta_RMS_ppm=difference,delta_mean_T=native['mean_B_T']-fixed['mean_B_T']))
        emit('fresh_remesh_comparison',sign=sign,delta_RMS_ppm=difference,delta_mean_mT=(native['mean_B_T']-fixed['mean_B_T'])*1000)
    fd=(pair[0]['fresh_remesh']['relative_variance']-pair[1]['fresh_remesh']['relative_variance'])/(2*h)
    ad=json.loads((ROOT/'validation/baseline_gradient.json').read_text())['gradient'][0]
    result=dict(passed=all(abs(r['delta_RMS_ppm'])<max(2,.0005*r['fixed_connectivity']['RMS_ppm']) for r in pair),exact_rigid_rotation_checks=mapping,quality=q,pairs=pair,fresh_remesh_FD=fd,fixed_connectivity_AD=ad,relative_gradient_difference=abs(fd-ad)/abs(ad),interpretation='Fresh meshes add discretization differences; this comparison is separate from the same-connectivity derivative test.',elapsed_s=time.perf_counter()-started)
    atomic_json(ROOT/'validation/physical_mapping_and_remesh.json',result);assert result['passed'],result
    emit('physical_mapping_and_remesh_passed',relative_gradient_difference=result['relative_gradient_difference'],elapsed_s=result['elapsed_s'])
if __name__=='__main__':main()
