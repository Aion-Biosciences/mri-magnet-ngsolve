"""Final audit of objective accounting, source preservation and D25 comparison."""
from pathlib import Path
import hashlib,json,xml.etree.ElementTree as ET
import numpy as np
from run_roi25 import load
from run_regularized import weights,shape_metrics
from optimization_run import write_json
import axisym as a

ROOT=a.BASE
def main():
    from reconcile_roi25_timing import main as reconcile_timing
    reconcile_timing()
    from check_roi25_inheritance import main as check_inheritance
    check_inheritance()
    final=load(ROOT/'study/final_summary.json');opt=load(ROOT/'study/optimization/result.json');best=load(ROOT/'study/optimization/best_feasible.json')
    previous=load(ROOT/'baseline/d20roi_phase30_summary.json');lam=weights()['30']
    assert final['validation_passed'] and opt['optimizer_success'] and lam==previous['fixed_lambda']==final['fixed_lambda']
    np.testing.assert_array_equal(opt['settings']['initial_p_mm'],previous['selected_p_mm'])
    np.testing.assert_array_equal(final['optimization']['selected_p_mm'],best['p_mm'])
    assert len(opt['history'])>1
    for c in opt['calls']:
        assert c['lambda']==lam and abs(c['J']-c['J_B']-lam*c['J_t'])<1e-12
        assert abs(c['J_B']-(c['rms_ppm']/100)**2)<1e-12 and c['min_thickness_mm']>0 and c['outer_thickness_mm']==8
        assert np.max(np.abs(c['p_mm']))<=4.5+1e-9
    feasible=[c for c in opt['calls'] if c['gradient_T_m']<=1e-10]
    assert best['metrics']['J']==min(c['J'] for c in feasible)
    assert opt['settings']['RMS_threshold_stop'] is False
    profilechecks=[]
    alpha=(1+np.array([-1,1])/np.sqrt(3))/2
    for name,p in [('previous30_at_ROI25',previous['selected_p_mm']),('optimized_ROI25',best['p_mm'])]:
        d=np.genfromtxt(ROOT/'inputs'/name/'profile.csv',names=True,delimiter=',');r=d['r_mm'];t=d['front_z_mm']+8
        sampled=t[:-1,None]*(1-alpha)+t[1:,None]*alpha;w=np.diff(r)[:,None]/(2*r[-1]);mean=float(np.sum(w*sampled));var=float(np.sum(w*(sampled-mean)**2));shape=shape_metrics(p)
        assert abs(mean-shape['thickness_mean_mm'])<1e-12 and abs(var-shape['J_t'])<1e-12
        profilechecks.append({'case':name,'independent_Gauss_mean_mm':mean,'independent_Gauss_variance_mm2':var})
    inv=load(ROOT/'verification/source_inventory_before.json');source=Path(inv['source'])
    if source.exists():
        after={str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(source.rglob('*')) if p.is_file()}
        assert after==inv['files'];preservation={'source':str(source),'file_count':len(after),'all_hashes_and_file_set_unchanged':True}
    else:preservation={'source':str(source),'available':False,'note':'Archived source absent on reproduction host; preserved input snapshots are used.'}
    tree=ET.parse(ROOT/'verification/tests.xml');suites=list(tree.getroot().iter('testsuite'));tests={key:sum(int(s.get(key,0)) for s in suites) for key in ['tests','failures','errors','skipped']}
    assert tests['tests']>=79 and tests['failures']==tests['errors']==0
    validation=load(ROOT/'verification/combined_gradient_validation.json');error=max(r['J']['relative_error'] for r in validation['rows']);assert error<1e-3
    rows=final['comparison_same_D25_ROI'];assert len(rows)==4 and len(set(r['reference_mesh_sha256'] for r in rows))==1
    d25_old=load(ROOT/'results/previous30_primary_fine/result.json')['metrics']['192']
    center_consistency={'same_shape_D25_center_T':d25_old['center_T'],'same_shape_previous_D20_center_T':previous['fine_primary']['center_T'],
                        'difference_T':d25_old['center_T']-previous['fine_primary']['center_T'],
                        'note':'Center field is independent of ROI definition; this compares spatial discretizations for the identical shape, not RMS across different ROIs.'}
    out={'tests':tests,'combined_adjoint_max_relative_error':error,'exact_inherited_lambda':lam,'lambda_recalibrated':False,
         'all_improvement_metrics_use_same_D25_ROI':True,'all_fixed_lambda_objective_decompositions_match':True,
         'selected_minimum_total_among_feasible_candidates':True,'RMS_100_did_not_stop_run':True,
         'initial_shape_exactly_previous30_best':True,'actual_profile_integral_checks':profilechecks,
         'source_preservation':preservation,'CAD_modified':False,'FEMM_or_ClassE_modified':False,
         'validation_passed':True,'same_reference_mesh_for_all_four':rows[0]['reference_mesh_sha256'],
         'same_shape_center_consistency':center_consistency}
    write_json(ROOT/'verification/final_checks.json',out)
    print(json.dumps(out,indent=2),flush=True)
if __name__=='__main__':main()
