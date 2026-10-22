"""Reproduce saved eight-variable cold solution and form twelve sensitivities."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import json,time,traceback,hashlib
import numpy as np
from telemetry import ROOT,atomic_json,emit,status,utc
from design_coordinates import physical_initial,from_physical,certified_local_box,to_physical
from shape_adjoint import ShapeEvaluator

def main():
    if (ROOT/'results/initial12.json').exists():raise RuntimeError('Initial result exists; no duplicate')
    assert json.loads((ROOT/'validation/geometry12.json').read_text())['passed']
    p=physical_initial();y=from_physical(p);start=time.perf_counter();status(stage='initial12_map_setup',optimization_started=False,optimizer_iterations=0)
    ev=ShapeEvaluator(ROOT/'reference/initial_mesh.vol',ROOT/'reference/initial_solution.sol',p)
    old=json.loads((ROOT/'reference/initial_result.json').read_text());J,m,v=ev.metrics();assert abs(m['RMS_ppm']-old['RMS_ppm'])<1e-5
    J,_,r=ev.evaluate(p,'initial12_reproduction',want_gradient=False)
    ev.save_checkpoint('reference_state',r);atomic_json(ROOT/'results/initial12.json',dict(**r,source_RMS_ppm=old['RMS_ppm'],reproduction_delta_ppm=r['RMS_ppm']-old['RMS_ppm'],preparation_elapsed_s=time.perf_counter()-start))
    emit('initial12_metrics',RMS_ppm=r['RMS_ppm'],mean_mT=r['mean_B_T']*1000,center_mT=r['center_Bmag_T']*1000,heights_mm=r['heights_mm'],xs_mm=r['xs_mm'],timing=r['timing_s'])
    g,gt,_=ev.gradient(tangents=True);assert gt['adjoint_and_tangent_max_abs']<1e-9
    r['gradient_per_rad_then_m']=g.tolist();r['gradient_timing_s']=gt;ev.last=r;ev.save_checkpoint('reference_adjoint',r)
    atomic_json(ROOT/'validation/initial_adjoint12.json',dict(utc=utc(),gradient=g.tolist(),timing=gt,passed_tangent_identity=True))
    bounds,cert=certified_local_box(ev,y)
    rng=np.random.default_rng(12023)
    for _ in range(50):
        yy=np.array([rng.uniform(a,b) for a,b in bounds]);q=ev.quality(to_physical(yy));assert q['min_det']>=cert['guaranteed_min_det']-1e-8 and q['max_relative_condition']<=cert['guaranteed_max_relative_condition']+1e-8
    atomic_json(ROOT/'validation/initial_local_box.json',dict(bounds=bounds,certificate=cert,random_quality_samples=50))
    emit('initial_adjoint12_complete',gradient=g.tolist(),timing=gt,local_mesh_certificate=cert)
    status(stage='initial12_complete_FD_pending',optimization_started=False,optimizer_iterations=0)
if __name__=='__main__':
    try:main()
    except BaseException as ex:
        (ROOT/'logs'/('initial12_failure_'+str(time.time_ns())+'.log')).write_text(traceback.format_exc(),encoding='utf-8');status(stage='initial12_failed',error=str(ex));raise
