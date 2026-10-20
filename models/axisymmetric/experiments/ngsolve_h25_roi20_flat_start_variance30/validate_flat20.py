"""Three-shape D20 comparison; reuse verified previous D20 solves verbatim."""
from pathlib import Path
import gc,hashlib,json,time
import numpy as np
import axisym as a
from material_law import SteelLaw
from optimization_run import write_json
from common_precision import model,evaluate_one
from run_regularized import shape_metrics,weights
from shape_adjoint import face_map
from run_flat20 import load,make_case
ROOT=a.BASE
MATERIALS=[('sensors2024','primary'),('ma2015','sensitivity')]
def arrays(tag,n=192):
    with np.load(ROOT/'results'/tag/f'field_{n}.npz') as d:return {key:d[key] for key in d.files}
def differences(left,right):
    for key in ['r_mm','z_mm','weight_mm3']:np.testing.assert_array_equal(left[key],right[key])
    w=left['weight_mm3']/left['weight_mm3'].sum()
    return {key:float(np.sqrt(w@(right[key]-left[key])**2)) for key in ['Br_T','Bz_T','Bmag_T','residual_ppm']}
def main():
    start=time.perf_counter();opt=load(ROOT/'study/optimization_summary.json');assert opt['optimizer_success']
    prior=load(ROOT/'baseline/previous_d20_summary.json')
    params={'flat_initial':np.zeros(10),'previous_d20':np.array(prior['selected_p_mm']),'optimized_flat_start':np.array(opt['selected_p_mm'])}
    np.testing.assert_array_equal(opt['initial_p_mm'],params['flat_initial'])
    cases={'flat_initial':'flat_initial','previous_d20':'optimized_ROI20','optimized_flat_start':'optimized_flat_start'}
    reuse=load(ROOT/'verification/reused_results.json')
    for folder in reuse['folders']:
        dest=ROOT/'results'/Path(folder['destination']).name
        actual={str(p.relative_to(dest)):hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()}
        assert actual==folder['files'],str(dest)
    specs=[('sensors2024',1.,3,1e-11,4.8,'primary_coarse'),('sensors2024',.5,4,1e-11,4.8,'primary_medium'),
           ('sensors2024',.25,4,1e-11,4.8,'primary_fine'),('ma2015',.5,4,1e-11,4.8,'sensitivity_medium'),
           ('ma2015',.25,4,1e-11,4.8,'sensitivity_fine'),('sensors2024',.5,4,1e-13,4.8,'primary_tight'),
           ('sensors2024',.5,4,1e-11,9.6,'primary_large_domain')]
    jobs=[];by={}
    for label,p in params.items():
        make_case(cases[label],p)
        for mat,h,order,tol,L,name in specs:
            tag=f'{label}_{name}';saved=ROOT/'results'/tag/'result.json'
            if saved.exists():
                result=load(saved);assert result['case']==cases[label] and result['L_m']==L and result['h_factor']==h and result['order']==order and result['tol']==tol
            else:result=a.solve(cases[label],L=L,h=h,order=order,tol=tol,tag=tag,steel_law=SteelLaw(mat))
            job={'case':label,'material':mat,'name':name,'tag':tag,'reused_previous_study':label=='previous_d20','result':result};jobs.append(job);by[label,name]=job
            write_json(ROOT/'study/validation_progress.json',{'jobs':jobs,'elapsed_s':time.perf_counter()-start});gc.collect()
    common={}
    for material,prefix in MATERIALS:
        m,sig=model(material)
        for label,p in params.items():common[label,material]=evaluate_one(m,sig,material,label,p)
        del m;gc.collect()
    checks=[];rows=[];lam=weights()['30']
    for label,p in params.items():
        shape=shape_metrics(p);assert shape['min_thickness_mm']>0 and shape['outer_thickness_mm']==8 and np.max(abs(p))<=4.5+1e-10
        for mat,prefix in MATERIALS:
            medium=by[label,prefix+'_medium'];fine=by[label,prefix+'_fine'];c=common[label,mat]
            fm=fine['result']['metrics']['192'];mm=medium['result']['metrics']['192'];cm=c['metrics']['192']
            mesh_diff=differences(arrays(medium['tag']),arrays(fine['tag']));common_diff=differences(arrays(fine['tag']),arrays(f'common_{label}_{mat}'))
            ch={'case':label,'material':mat,'medium_to_fine_RMS_change_ppm':fm['rms_ppm']-mm['rms_ppm'],'medium_to_fine_weighted_field_difference_RMS':mesh_diff,
                'common_minus_independent_fine_RMS_ppm':cm['rms_ppm']-fm['rms_ppm'],'common_vs_independent_weighted_field_difference_RMS':common_diff,
                'fine_n96_to_n192_RMS_change_ppm':fm['rms_ppm']-fine['result']['metrics']['96']['rms_ppm'],
                'fine_n24_to_n192_RMS_change_ppm':fm['rms_ppm']-fine['result']['metrics']['24']['rms_ppm']}
            ch['passed']=abs(ch['medium_to_fine_RMS_change_ppm'])<.01 and mesh_diff['residual_ppm']<.02 and abs(ch['common_minus_independent_fine_RMS_ppm'])<.02 and common_diff['residual_ppm']<.05 and abs(ch['fine_n96_to_n192_RMS_change_ppm'])<.01
            checks.append(ch);JB=(cm['rms_ppm']/100)**2
            rows.append({'case':label,'material':mat,'fixed_lambda':lam,**cm,**shape,'J_B':JB,'J_regularization':lam*shape['J_t'],'J_total':JB+lam*shape['J_t'],
                'active_bound_count':int(np.sum(abs(p)>4.5-1e-9)),'lower_bound_indices':np.flatnonzero(p<-4.5+1e-9).tolist(),'upper_bound_indices':np.flatnonzero(p>4.5-1e-9).tolist(),
                'gradient_constraint_active':abs(cm['gradient_T_m']-1e-10)<1e-7,'thickness_constraint_active':shape['min_thickness_mm']<1e-9,
                'ndof':c['ndof'],'reference_mesh_sha256':c['reference_mesh_sha256'],'reused_previous_study':label=='previous_d20'})
        medium=by[label,'primary_medium'];tight=by[label,'primary_tight'];large=by[label,'primary_large_domain']
        terr=tight['result']['metrics']['192']['rms_ppm']-medium['result']['metrics']['192']['rms_ppm'];derr=large['result']['metrics']['192']['rms_ppm']-medium['result']['metrics']['192']['rms_ppm']
        dfield=differences(arrays(medium['tag']),arrays(large['tag']))
        checks.append({'case':label,'kind':'tolerance_and_air_domain','tol1e13_minus_tol1e11_RMS_ppm':terr,'L9p6_minus_L4p8_RMS_ppm':derr,'large_domain_weighted_field_difference_RMS':dfield,
            'passed':abs(terr)<.001 and abs(derr)<.01 and dfield['residual_ppm']<.02})
    assert len(set(row['reference_mesh_sha256'] for row in rows))==1 and all(row['gradient_T_m']<=1e-10 for row in rows)
    primary={v['case']:v for v in rows if v['material']=='sensors2024'};flat=primary['flat_initial'];old=primary['previous_d20'];new=primary['optimized_flat_start']
    u,M=face_map();delta=M@(params['optimized_flat_start']-params['previous_d20']);dr=np.diff(u)
    dependence={'previous_to_new_RMS_change_ppm':new['rms_ppm']-old['rms_ppm'],'previous_to_new_total_objective_change':new['J_total']-old['J_total'],
        'previous_to_new_RMS_reduction_percent':100*(1-new['rms_ppm']/old['rms_ppm']),'previous_to_new_total_reduction_percent':100*(1-new['J_total']/old['J_total']),
        'flat_to_new_RMS_reduction_percent':100*(1-new['rms_ppm']/flat['rms_ppm']),'flat_to_new_total_reduction_percent':100*(1-new['J_total']/flat['J_total']),
        'coefficient_delta_inf_mm':float(np.max(abs(params['optimized_flat_start']-params['previous_d20']))),'actual_profile_max_abs_difference_mm':float(abs(delta).max()),
        'actual_profile_uniform_radial_RMS_difference_mm':float(np.sqrt(np.sum(dr*(delta[:-1]**2+delta[:-1]*delta[1:]+delta[1:]**2)/3))),
        'interpretation':'Comparison of two local searches with identical physics, coefficient box, and lambda. Different starts do not establish a global optimum.'}
    passed=all(c['passed'] for c in checks)
    out={'conditions':load(ROOT/'study/conditions.json'),'optimization':opt,'comparison_same_D20_ROI':rows,'checks':checks,'validation_passed':passed,'fixed_lambda':lam,
        'initial_dependence':dependence,'timing_s':{'validation_current_run':time.perf_counter()-start,'optimization':opt['timing_s'],'initial_project_preparation':load(ROOT/'verification/preparation.json')['wall_s']},
        'independent_jobs':jobs,'common_precision':[{'case':label,'material':mat,'reused_previous_study':label=='previous_d20','result':v} for (label,mat),v in common.items()],
        'reused_results_verified_byte_identical':True,'fresh_independent_solves':14,'reused_independent_solves':7,'fresh_common_solves':4,'reused_common_solves':2,
        'limitations':['Local constrained solution; no global-optimality proof.','Fine meshes validate forward metrics, not a fine-mesh reoptimization or strict stationarity proof.',
            'Finite air boundary checked by enlargement, not assumed equivalent to Kelvin.','Ma2015 is material sensitivity, not a guaranteed uncertainty bound.']}
    write_json(ROOT/'study/final_summary.json',out)
    print('VALIDATION COMPLETE',json.dumps({'passed':passed,'comparison':rows,'checks':checks,'initial_dependence':dependence,'timing_s':out['timing_s']},indent=2),flush=True)
    if not passed:raise RuntimeError('Numerical convergence gate failed; inspect before delivery')
if __name__=='__main__':main()
