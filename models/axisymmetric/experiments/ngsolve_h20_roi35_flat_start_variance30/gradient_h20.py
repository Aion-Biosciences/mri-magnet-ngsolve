"""Final-shape derivative verification with a retained step-size study."""
import gc,time
import numpy as np
import axisym as a
from run_regularized import make_model,weights
from optimization_run import write_json
ROOT=a.BASE
def final_gradient(p):
    start=time.perf_counter();m=make_model(weights()['30']);base=m.solve(p,zero=True);vec=m.g.vec.FV().NumPy().copy();gr,tm=m.adjoints()
    free=np.flatnonzero(abs(p)<4.49);rng=np.random.default_rng(3520);directions=[]
    if len(free):
        d=np.zeros(10);d[free]=rng.normal(size=len(free));directions.append(('central_free',d/np.linalg.norm(d)))
    d=rng.normal(size=10);d[p>4.49]=-abs(d[p>4.49]);d[p<-4.49]=abs(d[p<-4.49]);directions.append(('second_order_inward',d/np.linalg.norm(d)))
    rows=[];groups=[]
    for i,(scheme,d) in enumerate(directions):
        local=[];ad=float(np.asarray(gr['J'])@d)
        for eps in [.002,.001,.0005,.00025,.000125,.0000625]:
            assert max(abs(p+eps*d))<=4.5+1e-12
            m.g.vec.FV().NumPy()[:]=vec;plus=m.solve(p+eps*d)
            if scheme=='central_free':
                assert max(abs(p-eps*d))<=4.5+1e-12
                m.g.vec.FV().NumPy()[:]=vec;minus=m.solve(p-eps*d);fd=(plus['J']-minus['J'])/(2*eps)
            else:
                assert max(abs(p+2*eps*d))<=4.5+1e-12
                m.g.vec.FV().NumPy()[:]=vec;twice=m.solve(p+2*eps*d);fd=(-3*base['J']+4*plus['J']-twice['J'])/(2*eps)
            error=abs(ad-fd);row={'direction':i,'scheme':scheme,'step_mm':eps,'vector':d,'adjoint_J':ad,'FD_J':fd,'absolute_error':error,'passed_at_this_step':error<2e-7+1e-3*abs(ad)}
            rows.append(row);local.append(row)
        contraction=local[-1]['absolute_error']<=.4*local[0]['absolute_error'] or local[-1]['absolute_error']<1e-8
        groups.append({'direction':i,'scheme':scheme,'smallest_step_mm':local[-1]['step_mm'],'smallest_step_passed':local[-1]['passed_at_this_step'],'error_reduced_or_below_1e8':contraction,'passed':local[-1]['passed_at_this_step'] and contraction})
    result={'base':base,'free_indices_zero_based':free,'rows':rows,'directions':groups,'passed':all(v['passed'] for v in groups),'wall_s':time.perf_counter()-start,
        'criterion':'At smallest tested step, abs error < 2e-7 + 1e-3*abs(adjoint); error decreases from coarse step or is below 1e-8. All perturbations respect the coefficient box.',
        'coarse_steps_retained_as_truncation_error_evidence':True,'nonlinear_tolerance_or_adjoint_not_changed':True}
    archive=ROOT/'verification/final_gradient_steps_through_0p00025.json'
    if archive.exists():
        import json
        prior=json.loads(archive.read_text(encoding='utf-8'))
        result['this_attempt_wall_s']=result['wall_s'];result['prior_attempt_wall_s']=prior['wall_s'];result['wall_s']+=prior['wall_s']
        result['retained_prior_attempt']={'file':str(archive.relative_to(ROOT)),'passed':prior['passed'],'reason':'Central FD truncation error at 0.00025 mm slightly exceeded the unchanged criterion; added finer steps with second-order contraction evidence.'}
    write_json(ROOT/'verification/final_gradient_validation.json',result);del m;gc.collect();print('FINAL GRADIENT',result['passed'],groups,flush=True);return result
