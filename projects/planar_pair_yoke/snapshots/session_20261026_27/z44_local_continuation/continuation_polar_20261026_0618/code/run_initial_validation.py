import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import json,time,traceback,hashlib
from pathlib import Path
import numpy as np
import psutil
from homogeneity_engine import HomogeneityEngine,ROOT
from engine42 import emit,update_status,utc
from objective import value_and_derivative
from roi_evaluation import quadrature,metrics_from_vectors

def save(name,data):
    (ROOT/'results'/name).write_text(json.dumps(data,indent=2,allow_nan=False)+'\n',encoding='utf8')

def main():
    started=time.perf_counter()
    opt=json.loads((ROOT/'config/optimization.json').read_text())
    q=np.asarray(opt['initial_parameters'])
    e=HomogeneityEngine()
    J,_,r=e.evaluate_uniformity(q,gradient=False)
    e.g.Save(str(ROOT/'results/initial_savedmesh.sol'))
    r['ndof']=e.fes.ndof
    r['source_state_matches_same_mesh']=True
    r['peak_working_set_bytes']=getattr(psutil.Process().memory_info(),'peak_wset',psutil.Process().memory_info().rss)
    save('initial_metrics.json',r)
    vals=e.locations.evaluate_prepared(e.b,e.prepared,e.mesh,e.revision)
    np.savez_compressed(ROOT/'results/initial_ROI_values.npz',vectors=vals,weights=e.w,x_mm=e.x,z_mm=e.z)
    emit('initial_fixedROI_result',center_mT=r['center_Bmag_T']*1000,mean_mT=r['mean_B_T']*1000,RMS_ppm=r['RMS_ppm'],residual=r['state_solve']['final_relative_residual'],evaluation_s=r['total_s'])
    qrows=[]
    for nr,na in [(50,200),(100,400),(150,600)]:
        x,z,w=quadrature(e.config['ROI'],nradius=nr,nangle=na)
        prepared=e.locations.prepare(e.mesh,(x,z),e.revision,.001)
        v=e.locations.evaluate_prepared(e.b,prepared,e.mesh,e.revision)
        obj,met=value_and_derivative(v,w)
        qrows.append(dict(radial=nr,azimuth=na,points=w.size,**met))
    save('initial_quadrature.json',qrows)
    e.phase='gradient_validation'
    J,g,r=e.evaluate_uniformity(q,gradient=True)
    save('initial_with_gradient.json',dict(**r,gradient=g.tolist()))
    np.save(ROOT/'results/initial_gradient.npy',g)
    rng=np.random.default_rng(26026);d=rng.normal(size=42);d/=np.linalg.norm(d)
    analytic=float(g@d);rows=[]
    for h in [.001,.0005]:
        plus=e.evaluate_uniformity(q+h*d,gradient=False)[0]
        minus=e.evaluate_uniformity(q-h*d,gradient=False)[0]
        fd=(plus-minus)/(2*h)
        err=abs(fd-analytic)/max(abs(fd),abs(analytic),1e-14)
        rows.append(dict(step=h,analytic=analytic,finite_difference=fd,relative_error=err,plus_J=plus,minus_J=minus,
            Taylor_plus=abs(plus-J-h*analytic),Taylor_minus=abs(minus-J+h*analytic)))
        emit('gradient_direction_check',**rows[-1])
    rate=np.log2(rows[0]['Taylor_plus']/rows[1]['Taylor_plus']) if rows[1]['Taylor_plus']>0 else None
    passed=bool(rows[-1]['relative_error']<.005 and rate is not None and rate>1.7)
    outcome=dict(passed=passed,rows=rows,Taylor_order=rate,direction=d.tolist(),gradient_norm=float(np.linalg.norm(g)),
        finite_element_gradient=True,method='same-mesh nonlinear states;42 implicit reduced source tangents;relative-variance objective',
        required_relative_error=.005,required_Taylor_order=1.7,total_validation_wall_s=time.perf_counter()-started,
        actual_state_evaluations=e.objective_evaluations,gradient_evaluations=e.gradient_evaluations,
        peak_working_set_bytes=getattr(psutil.Process().memory_info(),'peak_wset',psutil.Process().memory_info().rss))
    save('gradient_validation.json',outcome)
    update_status(stage='gradient_validation_passed' if passed else 'gradient_validation_failed',optimizer_started=False,**outcome)
    if not passed:raise RuntimeError('FEM gradient validation failed; optimizer remains blocked')
    emit('validation_complete',passed=True,elapsed_s=outcome['total_validation_wall_s'],gradient_norm=outcome['gradient_norm'])

if __name__=='__main__':
    try:main()
    except Exception:
        (ROOT/'logs/initial_validation_failure.txt').write_text(traceback.format_exc(),encoding='utf8')
        raise
