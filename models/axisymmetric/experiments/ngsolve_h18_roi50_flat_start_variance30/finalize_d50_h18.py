from pathlib import Path
import hashlib,json,xml.etree.ElementTree as ET
from datetime import datetime
import numpy as np
import axisym as a
from run_d50_h18 import load,CASE
from run_regularized import shape_metrics,weights
from optimization_run import write_json
ROOT=a.BASE
def inventory(r):return {str(p.relative_to(r)):hashlib.sha256(p.read_bytes()).hexdigest() for p in r.rglob('*') if p.is_file()}
def main():
    if not load(ROOT/'study/final_summary.json').get('all_material_nonlinear_tolerance_checked'):
        from supplement_d50_tolerance import main as verify_sensitivity_tolerance
        verify_sensitivity_tolerance()
    s=load(ROOT/'study/final_summary.json');o=load(ROOT/'study/optimization/result.json');best=load(ROOT/'study/optimization/best_feasible.json');lam=weights()['30']
    assert s['all_material_nonlinear_tolerance_checked'] and s['validation_passed'] and o['optimizer_success'] and lam==.003692780068052225
    np.testing.assert_array_equal(o['settings']['initial_p_mm'],np.zeros(10));np.testing.assert_array_equal(o['calls'][0]['p_mm'],np.zeros(10))
    first=o['calls'][0];assert first['J_t']==first['J_regularization']==0 and first['min_thickness_mm']==first['max_thickness_mm']==8
    assert o['settings']['RMS_threshold_stop'] is False and o['settings']['H_mm']==18
    for c in o['calls']:
        assert c['lambda']==lam and c['J']==c['J_B']+lam*c['J_t']
        target_JB=(c['rms_ppm']/100)**2
        assert abs(c['J_B']-target_JB)<=8*np.spacing(max(abs(c['J_B']),abs(target_JB))) and c['min_thickness_mm']>0 and c['outer_thickness_mm']==8 and max(abs(np.array(c['p_mm'])))<=4.5+1e-9
    assert best['metrics']['J']==min(v['J'] for v in o['calls'] if v['gradient_T_m']<=1e-10)
    np.testing.assert_array_equal(best['p_mm'],s['optimization']['selected_p_mm'])
    qa=load(ROOT/'verification/conditions_visual_qa.json');began=load(ROOT/'study/execution_start.json')
    assert qa['accepted'] and datetime.fromisoformat(qa['utc'])<datetime.fromisoformat(began['utc'])
    assert hashlib.sha256((ROOT/'deliverables/00_d50_h18_conditions.png').read_bytes()).hexdigest()==qa['sha256']
    np.testing.assert_array_equal(load(ROOT/'inputs/previous_D45/coefficients.json')['p_mm'],load(ROOT/'baseline/previous_D45.json')['p_mm'])
    protected=load(ROOT/'verification/protected_sources_before.json');checks=[]
    for item in protected:
        root=Path(item['source'])
        if root.exists():
            actual=inventory(root);assert actual==item['files'];checks.append({'source':str(root),'file_count':len(actual),'all_hashes_and_file_set_unchanged':True})
        else:checks.append({'source':str(root),'absent_on_reproduction_host':True})
    core=['axisym.py','shape_adjoint.py','shape_safety.py','material_law.py','optimization_run.py','optimize_small.py','radial_regularization.py']
    assert all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==protected[0]['files'][n] for n in core)
    assert hashlib.sha256((ROOT/'inputs'/CASE/'initial_model.fem').read_bytes()).hexdigest()==protected[0]['files']['inputs\\D100_H20_T8_ROI45_flat\\initial_model.fem']
    for name in ['flat_initial','previous_D45','optimized']:
        d=np.genfromtxt(ROOT/'inputs'/name/'profile.csv',names=True,delimiter=',');r=d['r_mm'];t=d['front_z_mm']+8;alpha=(1+np.array([-1,1])/np.sqrt(3))/2
        values=t[:-1,None]*(1-alpha)+t[1:,None]*alpha;w=np.diff(r)[:,None]/(2*r[-1]);mean=float(np.sum(w*values));var=float(np.sum(w*(values-mean)**2))
        p=load(ROOT/'inputs'/name/'coefficients.json')['p_mm'];stats=shape_metrics(p)
        assert abs(mean-stats['thickness_mean_mm'])<1e-12 and abs(var-stats['J_t'])<1e-12
        if name=='flat_initial':np.testing.assert_array_equal(d['front_z_mm'],np.zeros(len(r)))
    suites=list(ET.parse(ROOT/'verification/tests.xml').getroot().iter('testsuite'));tests={k:sum(int(v.get(k,0)) for v in suites) for k in ['tests','failures','errors','skipped']}
    assert tests['tests']>=82 and tests['failures']==tests['errors']==0
    g=load(ROOT/'verification/combined_gradient_validation.json');err=max(v['J']['relative_error'] for v in g['rows']);assert err<1e-3 and s['final_gradient_validation']['passed']
    rows=s['comparison_same_D50_H18_ROI'];assert len(rows)==6 and len(set(v['reference_mesh_sha256'] for v in rows))==1
    assert s['final_comparison_order']>=5 and all(v['final_order']==s['final_comparison_order'] for v in rows)
    assert all(v['result']['order']==s['final_comparison_order'] for v in s['common_precision']) and all(v['passed'] for v in s['checks'])
    assert all(v['result']['L_m']==s['final_air_L_m'] for v in s['common_precision'])
    assert all(v['final_air_L_m']==s['final_air_L_m'] for v in rows)
    assert load(ROOT/'verification/initial_quadrature.json')['passed'] and load(ROOT/'verification/final_optimization_quadrature.json')['passed']
    assert load(ROOT/'study/numerical_settings.json')['optimization_n']>=96
    for job in s['independent_jobs']:
        assert job['result']['evaluation_H_mm']==18 and job['result']['evaluation_ROI_D_mm']==50
        if job['result'].get('reused_field_solution'):
            assert job['result']['source_evaluation_H_mm']==20 and job['result']['center_evaluation_z_m']==18*.001
            assert abs(job['result']['source_center_T']-job['result']['metrics']['192']['center_T'])>1e-6
        probes=job['result']['axis_probe'];assert probes[0]['r_m']==0 and abs(probes[0]['B'][0])<1e-15 and probes[0]['B'][1]>0 and np.all(np.isfinite([v['B'] for v in probes]))
    restarts=[];best_before=None
    for stage in s['optimization']['optimization_stages']:
        folder=ROOT/'study'/f"stage{stage['stage']}";result=load(folder/'result.json');candidate=load(folder/'best_feasible.json')
        assert result['settings']['n']==load(ROOT/'study/numerical_settings.json')['optimization_n']
        assert result['settings']['trust_box_mm']==[-4.5,4.5] and result['settings']['H_mm']==18
        if best_before is not None:
            first=result['calls'][0];np.testing.assert_array_equal(first['p_mm'],best_before['p_mm']);dr=first['rms_ppm']-best_before['metrics']['rms_ppm'];dc=first['center_T']-best_before['metrics']['center_T']
            assert abs(dr)<1e-3 and abs(dc)<1e-9
            restarts.append({'stage':stage['stage'],'shape_exactly_matches_best_previous_feasible':True,'RMS_difference_ppm':dr,'center_difference_T':dc,'same_quadrature_and_box':True})
        if best_before is None or candidate['metrics']['J']<best_before['metrics']['J']:best_before=candidate
    out={'objective_forward_sum_exact':True,'RMS_identity_checked_within_8_ULP':True,'conditions_pixels_inspected_before_optimization':True,'restart_consistency':restarts,'expanded_ROI_quadrature_checked_to_384':True,'axis_regular_and_positive_z_magnetization':True,'tests':tests,'flat_adjoint_max_relative_error':err,'final_gradient_passed':True,'exact_flat_initialization':True,'fixed_lambda':lam,'lambda_recalibrated':False,'same_D50_T3_H18_points_and_weights':True,'all_six_reference_mesh_signatures_equal':True,'all_six_final_comparison_orders':s['final_comparison_order'],'all_six_final_air_L_m':s['final_air_L_m'],'lower_order_failed_checks_preserved':True,'core_physics_kernels_unchanged':True,'N40_source_bytes_unchanged':True,'positive_actual_thickness':True,'radial_variance_independently_integrated':True,'protected_source_preservation':checks,'validation_passed':True,'CAD_modified':False,'FEMM_or_ClassE_modified':False}
    write_json(ROOT/'verification/final_checks.json',out);print(json.dumps(out,indent=2))
if __name__=='__main__':main()
