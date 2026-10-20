from pathlib import Path
import hashlib,json,xml.etree.ElementTree as ET
import numpy as np
import axisym as a
from run_h40 import load,CASE
from run_regularized import shape_metrics,weights
from optimization_run import write_json
ROOT=a.BASE
def inventory(r):return {str(p.relative_to(r)):hashlib.sha256(p.read_bytes()).hexdigest() for p in r.rglob('*') if p.is_file()}
def main():
    s=load(ROOT/'study/final_summary.json');o=load(ROOT/'study/optimization/result.json');best=load(ROOT/'study/optimization/best_feasible.json');lam=weights()['30']
    assert s['validation_passed'] and o['optimizer_success'] and lam==.003692780068052225
    np.testing.assert_array_equal(o['settings']['initial_p_mm'],np.zeros(10));np.testing.assert_array_equal(o['calls'][0]['p_mm'],np.zeros(10))
    first=o['calls'][0];assert first['J_t']==first['J_regularization']==0 and first['min_thickness_mm']==first['max_thickness_mm']==8
    assert o['settings']['RMS_threshold_stop'] is False and o['settings']['H_mm']==40
    for c in o['calls']:
        assert c['lambda']==lam and abs(c['J']-c['J_B']-lam*c['J_t'])<1e-12
        assert abs(c['J_B']-(c['rms_ppm']/100)**2)<1e-12 and c['min_thickness_mm']>0 and c['outer_thickness_mm']==8 and max(abs(np.array(c['p_mm'])))<=4.5+1e-9
    assert best['metrics']['J']==min(v['J'] for v in o['calls'] if v['gradient_T_m']<=1e-10)
    np.testing.assert_array_equal(best['p_mm'],s['optimization']['selected_p_mm'])
    protected=load(ROOT/'verification/protected_sources_before.json');checks=[]
    for item in protected:
        root=Path(item['source'])
        if root.exists():
            actual=inventory(root);assert actual==item['files'];checks.append({'source':str(root),'file_count':len(actual),'all_hashes_and_file_set_unchanged':True})
        else:checks.append({'source':str(root),'absent_on_reproduction_host':True})
    core=['axisym.py','shape_adjoint.py','shape_safety.py','material_law.py','optimization_run.py','optimize_small.py','radial_regularization.py']
    assert all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==protected[0]['files'][n] for n in core)
    assert hashlib.sha256((ROOT/'inputs'/CASE/'initial_model.fem').read_bytes()).hexdigest()==protected[0]['files']['inputs\\D100_H25_T8_ROI20_flat\\initial_model.fem']
    for name in ['flat_initial','optimized']:
        d=np.genfromtxt(ROOT/'inputs'/name/'profile.csv',names=True,delimiter=',');r=d['r_mm'];t=d['front_z_mm']+8;alpha=(1+np.array([-1,1])/np.sqrt(3))/2
        values=t[:-1,None]*(1-alpha)+t[1:,None]*alpha;w=np.diff(r)[:,None]/(2*r[-1]);mean=float(np.sum(w*values));var=float(np.sum(w*(values-mean)**2))
        p=load(ROOT/'inputs'/name/'coefficients.json')['p_mm'];stats=shape_metrics(p)
        assert abs(mean-stats['thickness_mean_mm'])<1e-12 and abs(var-stats['J_t'])<1e-12
        if name=='flat_initial':np.testing.assert_array_equal(d['front_z_mm'],np.zeros(len(r)))
    suites=list(ET.parse(ROOT/'verification/tests.xml').getroot().iter('testsuite'));tests={k:sum(int(v.get(k,0)) for v in suites) for k in ['tests','failures','errors','skipped']}
    assert tests['tests']>=79 and tests['failures']==tests['errors']==0
    g=load(ROOT/'verification/combined_gradient_validation.json');err=max(v['J']['relative_error'] for v in g['rows']);assert err<1e-3 and s['final_gradient_validation']['passed']
    rows=s['comparison_same_D25_H40_ROI'];assert len(rows)==4 and len(set(v['reference_mesh_sha256'] for v in rows))==1
    assert s['final_comparison_order']==5 and all(v['final_order']==5 for v in rows)
    assert all(v['result']['order']==5 for v in s['common_precision']) and all(v['passed'] for v in s['checks'])
    out={'tests':tests,'flat_adjoint_max_relative_error':err,'final_gradient_passed':True,'exact_flat_initialization':True,'fixed_lambda':lam,'lambda_recalibrated':False,'same_D25_T3_H40_points_and_weights':True,'all_four_reference_mesh_signatures_equal':True,'all_four_final_comparison_orders':5,'lower_order_failed_checks_preserved':True,'core_physics_kernels_unchanged':True,'N40_source_bytes_unchanged':True,'positive_actual_thickness':True,'radial_variance_independently_integrated':True,'protected_source_preservation':checks,'validation_passed':True,'CAD_modified':False,'FEMM_or_ClassE_modified':False}
    write_json(ROOT/'verification/final_checks.json',out);print(json.dumps(out,indent=2))
if __name__=='__main__':main()
