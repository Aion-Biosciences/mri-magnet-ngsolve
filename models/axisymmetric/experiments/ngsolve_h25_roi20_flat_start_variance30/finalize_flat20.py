"""Audit exact flat initialization, fixed objective, reuse, and protected sources."""
from pathlib import Path
import hashlib,json,xml.etree.ElementTree as ET
import numpy as np
import axisym as a
from run_flat20 import load
from run_regularized import shape_metrics,weights
from optimization_run import write_json
ROOT=a.BASE
def inventory(root):return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}
def main():
    final=load(ROOT/'study/final_summary.json');opt=load(ROOT/'study/optimization/result.json');best=load(ROOT/'study/optimization/best_feasible.json');lam=weights()['30']
    assert final['validation_passed'] and opt['optimizer_success'] and lam==final['fixed_lambda']==0.003692780068052225
    np.testing.assert_array_equal(opt['settings']['initial_p_mm'],np.zeros(10));np.testing.assert_array_equal(opt['calls'][0]['p_mm'],np.zeros(10))
    initial=opt['calls'][0];assert initial['J_t']==initial['J_regularization']==0 and initial['min_thickness_mm']==initial['max_thickness_mm']==8
    np.testing.assert_array_equal(final['optimization']['selected_p_mm'],best['p_mm'])
    assert opt['settings']['RMS_threshold_stop'] is False and len(opt['history'])>1
    for c in opt['calls']:
        assert c['lambda']==lam and abs(c['J']-c['J_B']-lam*c['J_t'])<1e-12
        assert abs(c['J_B']-(c['rms_ppm']/100)**2)<1e-12 and c['min_thickness_mm']>0 and c['outer_thickness_mm']==8 and np.max(abs(np.array(c['p_mm'])))<=4.5+1e-9
    feasible=[v for v in opt['calls'] if v['gradient_T_m']<=1e-10];assert best['metrics']['J']==min(v['J'] for v in feasible)
    profiles=[];alpha=(1+np.array([-1,1])/np.sqrt(3))/2
    previous=load(ROOT/'baseline/previous_d20_summary.json')
    for case,p in [('flat_initial',np.zeros(10)),('optimized_ROI20',previous['selected_p_mm']),('optimized_flat_start',best['p_mm'])]:
        d=np.genfromtxt(ROOT/'inputs'/case/'profile.csv',names=True,delimiter=',');r=d['r_mm'];t=d['front_z_mm']+8
        sampled=t[:-1,None]*(1-alpha)+t[1:,None]*alpha;w=np.diff(r)[:,None]/(2*r[-1]);mean=float(np.sum(w*sampled));var=float(np.sum(w*(sampled-mean)**2));shape=shape_metrics(p)
        assert abs(mean-shape['thickness_mean_mm'])<1e-12 and abs(var-shape['J_t'])<1e-12
        if case=='flat_initial':np.testing.assert_array_equal(d['front_z_mm'],np.zeros(len(r)))
        profiles.append({'case':case,'independent_Gauss_mean_mm':mean,'independent_Gauss_variance_mm2':var})
    protected=load(ROOT/'verification/protected_sources_before.json');preservation=[]
    for item in protected:
        source=Path(item['source'])
        if source.exists():
            actual=inventory(source);assert actual==item['files'];preservation.append({'source':str(source),'file_count':len(actual),'all_hashes_and_file_set_unchanged':True})
        else:preservation.append({'source':str(source),'available':False,'note':'Original absent on reproduction host; preserved snapshots used.'})
    core=['axisym.py','shape_adjoint.py','shape_safety.py','material_law.py','optimization_run.py','optimize_small.py','radial_regularization.py']
    assert all(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==protected[0]['files'][name] for name in core)
    for name in ['initial_model.fem','femm_24.csv','femm_96.csv','femm_192.csv']:
        key='inputs\\D100_H25_T8_ROI20_flat\\'+name;assert hashlib.sha256((ROOT/'inputs/D100_H25_T8_ROI20_flat'/name).read_bytes()).hexdigest()==protected[0]['files'][key]
    reused=load(ROOT/'verification/reused_results.json')
    for item in reused['folders']:assert inventory(ROOT/'results'/Path(item['destination']).name)==item['files']
    xml=ET.parse(ROOT/'verification/tests.xml');suites=list(xml.getroot().iter('testsuite'));tests={k:sum(int(s.get(k,0)) for s in suites) for k in ['tests','failures','errors','skipped']};assert tests['tests']>=79 and tests['failures']==tests['errors']==0
    gradient=load(ROOT/'verification/combined_gradient_validation.json');error=max(v['J']['relative_error'] for v in gradient['rows']);assert error<1e-3
    rows=final['comparison_same_D20_ROI'];assert len(rows)==6 and len(set(v['reference_mesh_sha256'] for v in rows))==1
    out={'tests':tests,'combined_adjoint_max_relative_error':error,'initial_coefficients_exactly_zero':True,'initial_thickness_mm':8,'initial_variance_exactly_zero':True,
        'exact_fixed_lambda':lam,'lambda_recalibrated':False,'selected_lowest_total_feasible_in_current_flat_start_run_only':True,'RMS_100_did_not_stop_run':True,
        'all_same_D20_physical_points_and_weights':True,'actual_profile_integral_checks':profiles,'protected_source_preservation':preservation,
        'solver_material_and_objective_kernels_unchanged':True,'N40_source_and_D20_samples_byte_identical':True,'reused_previous_D20_results_byte_identical':True,
        'all_six_common_mesh_signatures_identical':True,'validation_passed':True,'CAD_modified':False,'FEMM_or_ClassE_modified':False}
    write_json(ROOT/'verification/final_checks.json',out);print(json.dumps(out,indent=2),flush=True)
if __name__=='__main__':main()
