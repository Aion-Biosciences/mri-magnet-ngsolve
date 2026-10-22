"""Sequential same-connectivity FD/Taylor checks; no optimizer until passed."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import json,time,traceback,hashlib
import numpy as np
from shape_adjoint import ShapeEvaluator
from design_coordinates import physical_initial,from_physical,to_physical,chain_gradient,certified_local_box
from telemetry import ROOT,atomic_json,emit,status,utc
from evaluate_stage2 import evaluate
from stop_control import check_stop

def main():
    check_stop();out=ROOT/'validation/gradient12.json'
    if out.exists():raise RuntimeError('Validation result exists; inspect instead of overwriting')
    p=physical_initial();ev=ShapeEvaluator(ROOT/'reference/initial_mesh.vol',ROOT/'checkpoints/reference_adjoint/solution.sol',p)
    gdata=json.loads((ROOT/'validation/initial_adjoint12.json').read_text());g=np.array(gdata['gradient']);J,m,_=ev.metrics();coeff=ev.u.vec.FV().NumPy().copy();start=time.perf_counter()
    # Residual AD checks at fixed FE coefficients, independent of optimizer/adjoint.
    saved_residual=ROOT/'validation/residual_AD12.json'
    residual_checks=json.loads(saved_residual.read_text())['checks'] if saved_residual.exists() else []
    assert all(q['relative_L2_error']<1e-5 for q in residual_checks)
    for i in range(len(residual_checks),12):
        check_stop();h=1e-5 if i<4 else 1e-8;step=np.eye(12)[i]*h
        rp=ev.u.vec.CreateVector();ev.partial[i].Apply(ev.u.vec,rp);ad=rp.FV().NumPy().copy()[ev.free]
        values=[]
        for sign in (1,-1):
            ev.set_theta(p+sign*step);ev.form.Apply(ev.u.vec,ev.res);values.append(ev.res.FV().NumPy().copy()[ev.free])
        ev.set_theta(p);fd=(values[0]-values[1])/(2*h);rel=float(np.linalg.norm(fd-ad)/np.linalg.norm(ad))
        row=dict(component=i,physical_unit='rad' if i<4 else 'm',step=h,relative_L2_error=rel);residual_checks.append(row);emit('residual_AD_check',**row)
        atomic_json(ROOT/'validation/residual_AD12.json',dict(checks=residual_checks,passed=all(r['relative_L2_error']<1e-5 for r in residual_checks)))
        assert rel<1e-5,row
    # Tangents only predict an initial iterate; every solve retains the same residual tolerance.
    # This avoids needless Newton steps for small FD perturbations.
    ev.set_theta(p);ev.u.vec.FV().NumPy()[:]=coeff
    rebuilt,gt,_=ev.gradient(tangents=True);assert np.max(abs(rebuilt-g))<1e-10
    emit('FD_tangent_predictor_ready',timing=gt)
    records=[]
    def one(p1,label):
        check_stop();dest=ROOT/'validation'/('FD_'+label+'.json')
        if dest.exists():
            r=json.loads(dest.read_text());assert np.max(abs(np.array(r['design_physical'])-p1))<1e-16
            return r['relative_variance'],r
        ev.set_theta(p);ev.u.vec.FV().NumPy()[:]=coeff
        j,_,r=ev.evaluate(p1,label,want_gradient=False);atomic_json(dest,r);return j,r
    # Each NEW horizontal direction: two central steps demonstrate consistency.
    # Reuse the prior verified rotation/vertical implementation. Mixed twelve
    # directions and residual checks cover their combination with new motion.
    tests=[('horizontal_fine_'+str(i),np.eye(12)[8+i]*.001,[.002,.001]) for i in range(4)]
    mixed=np.r_[np.deg2rad([.4,-.3,.25,-.35]),np.array([.12,-.10,.09,-.11])*.001,np.array([-.14,.11,-.09,.13])*.001]
    tests += [('mixed12',mixed,[.1,.05,.025])]
    for name,direction,steps in tests:
        ad=float(g@direction);rows=[]
        steps=list(steps);n=0
        while n<len(steps):
            h=steps[n]
            jp,rp=one(p+h*direction,name+'_h'+str(n)+'_plus');jm,rm=one(p-h*direction,name+'_h'+str(n)+'_minus')
            fd=(jp-jm)/(2*h);error=abs(fd-ad);rel=error/max(abs(ad),1e-14)
            rows.append(dict(h=h,AD=ad,central_FD=fd,absolute_error=error,relative_error=rel,Taylor_plus_remainder=abs(jp-J-h*ad),Taylor_minus_remainder=abs(jm-J+h*ad)))
            emit('gradient_FD_check',direction=name,**rows[-1]);atomic_json(ROOT/'validation'/('direction_'+name+'.json'),dict(direction=direction.tolist(),rows=rows))
            if n==len(steps)-1 and rows[-1]['relative_error']>=5e-4 and rows[-1]['absolute_error']>=1e-13:
                if len(steps)>=9:raise RuntimeError('FD refinement did not reach the unchanged accuracy criterion: '+name)
                steps.append(h*.5)
            n+=1
        pass_fd=rows[-1]['relative_error']<5e-4 or rows[-1]['absolute_error']<1e-13
        # No false precision test when subtraction reaches solver roundoff.
        fd_orders=[float(np.log(rows[j-1]['absolute_error']/rows[j]['absolute_error'])/np.log(steps[j-1]/steps[j])) if min(rows[j-1]['absolute_error'],rows[j]['absolute_error'])>1e-14 else None for j in range(1,len(rows))]
        rem_orders=[float(np.log(rows[j-1]['Taylor_plus_remainder']/rows[j]['Taylor_plus_remainder'])/np.log(steps[j-1]/steps[j])) for j in range(1,len(rows))]
        item=dict(name=name,rows=rows,FD_error_orders=fd_orders,Taylor_orders=rem_orders,passed=pass_fd);records.append(item)
        atomic_json(ROOT/'validation/directions_partial.json',records);assert pass_fd,item
    # Check optimizer-coordinate chain through the SAME physical map using mixed FD.
    y=from_physical(p);dy=np.array([.4,-.3,.2,-.25,.1,-.08,.06,-.07,-.08,.06,-.07,.09]);cg=chain_gradient(y,g);ad=float(cg@dy);chain_rows=[]
    chain_steps=[.02,.01];n=0
    while n<len(chain_steps):
        h=chain_steps[n]
        jp,_=one(to_physical(y+h*dy),'scaled_mixed_h'+str(n)+'_plus');jm,_=one(to_physical(y-h*dy),'scaled_mixed_h'+str(n)+'_minus');fd=(jp-jm)/(2*h)
        chain_rows.append(dict(h=h,AD=ad,FD=fd,relative_error=abs(fd-ad)/max(abs(ad),1e-14)))
        if n==len(chain_steps)-1 and chain_rows[-1]['relative_error']>=5e-4:
            if len(chain_steps)>=9:raise RuntimeError('Scaled mixed FD refinement failed unchanged accuracy criterion')
            chain_steps.append(h*.5)
        n+=1
    assert chain_rows[-1]['relative_error']<5e-4,chain_rows
    box,certificate=certified_local_box(ev,y)
    ev.set_theta(p);ev.u.vec.FV().NumPy()[:]=coeff
    # Independent freshly generated physical mesh for one combined perturbation.
    fresh_p=p+.025*mixed;oldj,oldrec=one(fresh_p,'mixed12_h2_plus')
    fresh=evaluate(fresh_p[:4],'independent_mixed12',heights_mm=fresh_p[4:8]*1000,xs_mm=fresh_p[8:]*1000)
    diff=fresh['RMS_ppm']-oldrec['RMS_ppm'];assert abs(diff)<max(10.,.01*fresh['RMS_ppm'])
    result=dict(utc=utc(),passed=True,elapsed_s=time.perf_counter()-start,residual_AD=residual_checks,physical_direction_tests=records,scaled_chain_tests=chain_rows,local_mesh_certificate=certificate,independent_mesh_delta_RMS_ppm=diff,initial_gradient=g.tolist(),initial_metrics=m,all_points_and_weights_unchanged=True,prior_angle_height_validation='reference/prior_gradient8.json',new_horizontal_and_mixed_checks=True)
    atomic_json(out,result)
    names=['shape_adjoint.py','case_spec.py','design_coordinates.py','mesh_kernel.py','material_law.py','objective.py','roi_evaluation.py','evaluate_stage2.py','stop_control.py']
    atomic_json(ROOT/'validation/optimization_release.json',dict(utc=utc(),released=True,method_sha256={n:hashlib.sha256((ROOT/'code'/n).read_bytes()).hexdigest() for n in names},validation_file='gradient12.json'))
    emit('gradient12_validation_complete',elapsed_s=result['elapsed_s'],independent_mesh_delta_RMS_ppm=diff,local_mesh_certificate=certificate)
    status(stage='gradient12_validated_ready_to_optimize',optimization_started=False)
if __name__=='__main__':
    try:main()
    except BaseException as ex:
        (ROOT/'logs'/('validation12_failure_'+str(time.time_ns())+'.log')).write_text(traceback.format_exc(),encoding='utf-8');status(stage='gradient12_validation_failed',error=str(ex));raise
