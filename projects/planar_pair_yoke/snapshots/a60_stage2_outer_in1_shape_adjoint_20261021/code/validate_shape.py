import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import hashlib,json,time,traceback
import numpy as np
from shape_adjoint import ShapeEvaluator
from telemetry import ROOT,atomic_json,emit,status

def main():
    started=time.perf_counter();status(stage='gradient_validation',optimizer_iterations=0,optimization_started=False)
    ev=ShapeEvaluator(ROOT/'reference/initial_mesh.vol',ROOT/'reference/initial_solution.sol')
    saved=json.loads((ROOT/'reference/initial_result.json').read_text());J,m,Bv=ev.metrics()
    native=np.asarray(ev.physical_B(ev.points));error=float(np.max(abs(native-Bv)))
    initial=dict(ROI_sparse_native_max_abs_T=error,RMS_ppm=m['RMS_ppm'],RMS_reference_difference_ppm=m['RMS_ppm']-saved['RMS_ppm'],mean_difference_T=m['mean_B_T']-saved['mean_B_T'],mesh_quality=ev.quality(ev.base))
    assert error<2e-12,initial
    assert abs(initial['RMS_reference_difference_ppm'])<1e-5,initial
    atomic_json(ROOT/'validation/operator_check.json',initial);emit('ROI_operator_validation',**initial)
    if (ROOT/'validation/residual_partial_check.json').exists() and (ROOT/'validation/baseline_gradient.json').exists():
        baseline=json.loads((ROOT/'validation/baseline_gradient.json').read_text());checkpoint=ROOT/'checkpoints/reference_adjoint';metadata=json.loads((checkpoint/'checkpoint.json').read_text())
        assert metadata['mesh_sha256']==ev.mesh_sha and hashlib.sha256((checkpoint/'solution.sol').read_bytes()).hexdigest()==metadata['solution_sha256']
        ev.u.Load(str(checkpoint/'solution.sol'));ev.set_theta(ev.base);ev.form.Apply(ev.u.vec,ev.res)
        assert np.linalg.norm(ev.res.FV().NumPy()[ev.free])/ev.res_scale<ev.config['numerics']['nonlinear_relative_residual']
        J,m,Bv=ev.metrics();assert abs(J-baseline['metrics']['relative_variance'])<1e-15
        grad=np.asarray(baseline['gradient']);partial_checks=json.loads((ROOT/'validation/residual_partial_check.json').read_text())
        emit('saved_baseline_and_residual_AD_checks_reused',gradient_per_rad=grad.tolist())
    else:
        state=ev.solve_state(ev.base,'baseline_loaded');J,m,Bv=ev.metrics();grad,timing,parts=ev.gradient(Bv,tangents=True)
        assert timing['adjoint_and_tangent_max_abs']<1e-12
        ev.last=dict(angles_rad=ev.base.tolist(),angles_deg=np.rad2deg(ev.base).tolist(),**m,state=state,gradient_per_rad=grad.tolist(),timing_s=timing)
        ev.save_checkpoint('reference_adjoint',ev.last)
        atomic_json(ROOT/'validation/baseline_gradient.json',dict(initial=initial,metrics=m,gradient=grad.tolist(),timing=timing,state=state))
        emit('baseline_adjoint_gradient',gradient_per_rad=grad.tolist(),timing_s=timing,**m)
        partial_checks=[];h=1e-5
        for i in range(4):
            d=np.zeros(4);d[i]=h;ev.set_theta(ev.base+d);ev.form.Apply(ev.u.vec,ev.res);plus=ev.res.FV().NumPy().copy()
            ev.set_theta(ev.base-d);ev.form.Apply(ev.u.vec,ev.res);minus=ev.res.FV().NumPy().copy()
            fd=(plus-minus)/(2*h);ad=parts[i].FV().NumPy();delta=np.linalg.norm((fd-ad)[ev.free]);scale=np.linalg.norm(ad[ev.free]);relative=float(delta/scale)
            partial_checks.append(dict(i=i,h_rad=h,relative_L2=relative,max_abs=float(np.max(abs((fd-ad)[ev.free])))))
        ev.set_theta(ev.base);assert max(c['relative_L2'] for c in partial_checks)<1e-5,partial_checks
        atomic_json(ROOT/'validation/residual_partial_check.json',partial_checks);emit('residual_shape_AD_validated',checks=partial_checks)
    original=ev.u.vec.FV().NumPy().copy()
    # First angle, then all components and a mixed direction; common connectivity throughout.
    directions=[('angle0',np.array([1.,0,0,0])),('angle1',np.array([0.,1,0,0])),('angle2',np.array([0.,0,1,0])),('angle3',np.array([0.,0,0,1])),('mixed',np.array([.37,-.51,.29,.71]))]
    checks=[];completed={}
    for path in (ROOT/'results').glob('evaluation_record_*.json'):
        rec=json.loads(path.read_text());completed[rec['label']]=rec
    for name,d in directions:
        d=d/np.linalg.norm(d);expected=float(grad@d);entries=[]
        for hdeg in (.2,.1,.05):
            h=np.deg2rad(hdeg);values=[]
            for sign in (1,-1):
                ev.u.vec.FV().NumPy()[:]=original
                label=f'check_{name}_{hdeg}_{sign}'
                if label in completed:
                    record=completed[label];assert np.max(abs(np.array(record['angles_rad'])-(ev.base+sign*h*d)))<1e-14;value=record['relative_variance'];emit('completed_gradient_sample_reused',label=label)
                else:value,_,record=ev.evaluate(ev.base+sign*h*d,label,want_gradient=False)
                values.append(value)
            fd=(values[0]-values[1])/(2*h);entry=dict(h_deg=hdeg,FD=fd,AD=expected,absolute_error=abs(fd-expected),relative_error=abs(fd-expected)/max(abs(expected),1e-12),Taylor_plus_abs=abs(values[0]-J-h*expected),Taylor_minus_abs=abs(values[1]-J+h*expected))
            entries.append(entry);emit('state_FD_gradient_check',direction=name,**entry)
            atomic_json(ROOT/'validation/gradient_checks_partial.json',checks+[dict(direction=name,entries=entries)])
        # Last two should agree tightly. A nearly zero component uses an absolute guard.
        passed=bool(entries[-1]['relative_error']<.003 or entries[-1]['absolute_error']<2e-9)
        if not passed:raise RuntimeError('Shape gradient finite-difference validation failed: '+name+str(entries))
        checks.append(dict(direction=name,vector=d.tolist(),entries=entries,passed=passed))
    ev.set_theta(ev.base);ev.u.vec.FV().NumPy()[:]=original
    final=dict(passed=True,operator=initial,residual_partial=partial_checks,gradient=grad.tolist(),gradient_checks=checks,elapsed_s=time.perf_counter()-started,optimizer_started=False)
    atomic_json(ROOT/'validation/shape_gradient_validation.json',final);status(stage='gradient_validation_complete',gradient_validated=True,optimizer_iterations=0)
    emit('gradient_validation_complete',elapsed_s=final['elapsed_s'],gradient_per_rad=grad.tolist())

if __name__=='__main__':
    try:main()
    except BaseException:
        (ROOT/'logs'/('gradient_validation_failure_'+str(time.time_ns())+'.log')).write_text(traceback.format_exc(),encoding='utf-8');status(stage='gradient_validation_failed');raise
