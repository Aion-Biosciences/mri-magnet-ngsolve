"""Common fine reference mesh and independent physical remesh D25 validation."""
from pathlib import Path
import gc,json,time
import numpy as np
import axisym as a
from material_law import SteelLaw
from optimization_run import write_json
from common_precision import model,evaluate_one
from run_regularized import shape_metrics,weights
from run_roi25 import load,make_case

ROOT=a.BASE
MATERIALS=[('sensors2024','primary'),('ma2015','sensitivity')]
def differences(left,right):
    for key in ['r_mm','z_mm','weight_mm3']:np.testing.assert_array_equal(left[key],right[key])
    w=left['weight_mm3']/left['weight_mm3'].sum()
    return {key:float(np.sqrt(w@(right[key]-left[key])**2)) for key in ['Br_T','Bz_T','Bmag_T','residual_ppm']}
def arrays(tag,n=192):
    with np.load(ROOT/'results'/tag/f'field_{n}.npz') as d:return {key:d[key] for key in d.files}
def main():
    start=time.perf_counter();opt=load(ROOT/'study/optimization_summary.json');assert opt['optimizer_success']
    params={'previous30':np.array(opt['initial_p_mm']),'optimized':np.array(opt['selected_p_mm'])}
    case_names={'previous30':'previous30_at_ROI25','optimized':'optimized_ROI25'}
    jobs=[];by={}
    specs=[('sensors2024',1.,3,1e-11,4.8,'primary_coarse'),('sensors2024',.5,4,1e-11,4.8,'primary_medium'),
           ('sensors2024',.25,4,1e-11,4.8,'primary_fine'),('ma2015',.5,4,1e-11,4.8,'sensitivity_medium'),
           ('ma2015',.25,4,1e-11,4.8,'sensitivity_fine'),('sensors2024',.5,4,1e-13,4.8,'primary_tight'),
           ('sensors2024',.5,4,1e-11,9.6,'primary_large_domain')]
    for label,p in params.items():
        make_case(case_names[label],p)
        for material,h,order,tol,L,name in specs:
            tag=f'{label}_{name}';saved=ROOT/'results'/tag/'result.json'
            if saved.exists():
                result=load(saved)
                assert result['case']==case_names[label] and result['L_m']==L and result['h_factor']==h and result['order']==order and result['tol']==tol
            else:result=a.solve(case_names[label],L=L,h=h,order=order,tol=tol,tag=tag,steel_law=SteelLaw(material))
            job={'case':label,'material':material,'name':name,'tag':tag,'result':result};jobs.append(job);by[label,name]=job
            write_json(ROOT/'study/validation_progress.json',{'jobs':jobs,'elapsed_s':time.perf_counter()-start})
            gc.collect()
    common={}
    for material,prefix in MATERIALS:
        m,sig=model(material)
        for label,p in params.items():
            common[label,material]=evaluate_one(m,sig,material,label,p)
        del m;gc.collect()
    checks=[];rows=[];lam=weights()['30']
    for label,p in params.items():
        shape=shape_metrics(p)
        assert shape['min_thickness_mm']>0 and shape['outer_thickness_mm']==8 and np.max(abs(p))<=4.5+1e-10
        for material,prefix in MATERIALS:
            medium=by[label,prefix+'_medium'];fine=by[label,prefix+'_fine'];c=common[label,material]
            fm=fine['result']['metrics']['192'];mm=medium['result']['metrics']['192'];cm=c['metrics']['192']
            mesh_diff=differences(arrays(medium['tag']),arrays(fine['tag']))
            common_diff=differences(arrays(fine['tag']),arrays(f'common_{label}_{material}'))
            check={'case':label,'material':material,'medium_to_fine_RMS_change_ppm':fm['rms_ppm']-mm['rms_ppm'],
                   'medium_to_fine_weighted_field_difference_RMS':mesh_diff,
                   'common_minus_independent_fine_RMS_ppm':cm['rms_ppm']-fm['rms_ppm'],
                   'common_vs_independent_weighted_field_difference_RMS':common_diff,
                   'fine_n96_to_n192_RMS_change_ppm':fm['rms_ppm']-fine['result']['metrics']['96']['rms_ppm'],
                   'fine_n24_to_n192_RMS_change_ppm':fm['rms_ppm']-fine['result']['metrics']['24']['rms_ppm']}
            check['passed']=(abs(check['medium_to_fine_RMS_change_ppm'])<.01 and mesh_diff['residual_ppm']<.02 and
                             abs(check['common_minus_independent_fine_RMS_ppm'])<.02 and common_diff['residual_ppm']<.05 and
                             abs(check['fine_n96_to_n192_RMS_change_ppm'])<.01)
            checks.append(check)
            JB=(cm['rms_ppm']/100)**2
            rows.append({'case':label,'material':material,'fixed_lambda':lam,**cm,**shape,'J_B':JB,'J_regularization':lam*shape['J_t'],
                         'J_total':JB+lam*shape['J_t'],'active_bound_count':int(np.sum(abs(p)>4.5-1e-9)),
                         'ndof':c['ndof'],'reference_mesh_sha256':c['reference_mesh_sha256']})
        medium=by[label,'primary_medium'];tight=by[label,'primary_tight'];large=by[label,'primary_large_domain']
        tighterr=tight['result']['metrics']['192']['rms_ppm']-medium['result']['metrics']['192']['rms_ppm']
        domainerr=large['result']['metrics']['192']['rms_ppm']-medium['result']['metrics']['192']['rms_ppm']
        domainfields=differences(arrays(medium['tag']),arrays(large['tag']))
        checks.append({'case':label,'kind':'tolerance_and_air_domain','tol1e13_minus_tol1e11_RMS_ppm':tighterr,
                       'L9p6_minus_L4p8_RMS_ppm':domainerr,'large_domain_weighted_field_difference_RMS':domainfields,
                       'passed':abs(tighterr)<.001 and abs(domainerr)<.01 and domainfields['residual_ppm']<.02})
    assert len(set(r['reference_mesh_sha256'] for r in rows))==1
    primary={r['case']:r for r in rows if r['material']=='sensors2024'}
    assert all(r['gradient_T_m']<=1e-10 for r in rows)
    passed=all(c['passed'] for c in checks)
    out={'conditions':load(ROOT/'study/conditions.json'),'optimization':opt,'comparison_same_D25_ROI':rows,'checks':checks,
         'validation_passed':passed,'fixed_lambda':lam,'lambda_recalibrated':False,
         'same_ROI_primary_RMS_reduction_percent':100*(1-primary['optimized']['rms_ppm']/primary['previous30']['rms_ppm']),
         'same_ROI_total_objective_reduction_percent':100*(1-primary['optimized']['J_total']/primary['previous30']['J_total']),
         'timing_s':{'validation':time.perf_counter()-start,'optimization':opt['timing_s'],
                     'initial_project_preparation':load(ROOT/'verification/preparation.json')['wall_s']},
         'independent_jobs':jobs,
         'common_precision':[{'case':label,'material':material,'result':res} for (label,material),res in common.items()],
         'limitations':['Local constrained solution starting from completed D20 ROI phase30 shape, not a global optimum.',
                        'All improvement statements compare the same D25/T3/H25 ROI.',
                        'Fixed lambda is inherited without recalibration. Thickness variance does not penalize mean thickness.',
                        'Finite air domain is checked by enlargement, not assumed identical to Kelvin boundary.',
                        'Two steel inputs are material sensitivity cases, not guaranteed uncertainty bounds.']}
    write_json(ROOT/'study/final_summary.json',out)
    print('VALIDATION COMPLETE',json.dumps({'passed':passed,'comparison':rows,'checks':checks,'timing_s':out['timing_s']},indent=2),flush=True)
    if not passed:raise RuntimeError('D25 numerical convergence gate failed; inspect details before delivery')
if __name__=='__main__':main()
