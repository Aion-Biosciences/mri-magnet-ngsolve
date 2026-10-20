"""Independent forward convergence and identical-reference-mesh H40 comparison."""
from pathlib import Path
import gc,time
import numpy as np
import axisym as a
from material_law import SteelLaw
from run_h40 import load,make_case
from run_regularized import shape_metrics,weights,make_model
from common_precision import model,evaluate_one,signature
from optimization_run import write_json
ROOT=a.BASE
MATERIALS=[('sensors2024','primary'),('ma2015','sensitivity')]
def arrays(tag,n=192):
    with np.load(ROOT/'results'/tag/f'field_{n}.npz') as d:return {k:d[k] for k in d.files}
def differences(left,right):
    for k in ['r_mm','z_mm','weight_mm3']:np.testing.assert_array_equal(left[k],right[k])
    w=left['weight_mm3']/left['weight_mm3'].sum()
    return {k:float(np.sqrt(w@(right[k]-left[k])**2)) for k in ['Br_T','Bz_T','Bmag_T','residual_ppm']}
from gradient_h40 import final_gradient

def extra_order(label,mat,prefix):
    folder=ROOT/'results'/f'{label}_{prefix}_fine';tag=f'{label}_{prefix}_extra_order';saved=ROOT/'results'/tag/'result.json';original=a.geometry
    def fixed(case,L,h,boundary='finite',order=5):
        assert case.name==label and L==4.8 and h==.25 and boundary=='finite' and order==5
        ref=load(case/'reference.json');ref.update(kelvin_ri_m=None,kelvin_ro_m=None)
        return a.ng.Mesh(str(folder/'mesh.vol')),ref
    a.geometry=fixed
    try:result=load(saved) if saved.exists() else a.solve(label,L=4.8,h=.25,order=5,tol=1e-11,tag=tag,steel_law=SteelLaw(mat))
    finally:a.geometry=original
    sig=signature(a.ng.Mesh(str(folder/'mesh.vol')));assert sig==signature(a.ng.Mesh(str(saved.parent/'mesh.vol')))
    fine=load(folder/'result.json');delta=result['metrics']['192']['rms_ppm']-fine['metrics']['192']['rms_ppm'];field=differences(arrays(f'{label}_{prefix}_fine'),arrays(tag))
    quad=result['metrics']['192']['rms_ppm']-result['metrics']['96']['rms_ppm']
    check={'case':label,'material':mat,'old_order':4,'new_order':5,'h_factor':.25,'identical_spatial_mesh_sha256':sig,'p5_minus_p4_RMS_ppm':delta,'weighted_field_difference_RMS':field,'n96_to_n192_RMS_ppm':quad,'passed':abs(delta)<.01 and field['residual_ppm']<.02 and abs(quad)<.01}
    return {'case':label,'material':mat,'name':prefix+'_extra_order','tag':tag,'result':result},check
def main():
    start=time.perf_counter();opt=load(ROOT/'study/optimization_summary.json');assert opt['optimizer_success'];lam=weights()['30']
    params={'flat_initial':np.zeros(10),'optimized':np.array(opt['selected_p_mm'])};jobs=[];by={}
    grad=final_gradient(params['optimized'])
    specs=[('sensors2024',1.,3,1e-11,4.8,'primary_coarse'),('sensors2024',.5,4,1e-11,4.8,'primary_medium'),('sensors2024',.25,4,1e-11,4.8,'primary_fine'),('ma2015',.5,4,1e-11,4.8,'sensitivity_medium'),('ma2015',.25,4,1e-11,4.8,'sensitivity_fine'),('sensors2024',.5,4,1e-13,4.8,'primary_tight'),('sensors2024',.5,4,1e-11,9.6,'primary_large_domain')]
    for label,p in params.items():
        make_case(label,p)
        for mat,h,order,tol,L,name in specs:
            tag=f'{label}_{name}';saved=ROOT/'results'/tag/'result.json'
            result=load(saved) if saved.exists() else a.solve(label,L=L,h=h,order=order,tol=tol,tag=tag,steel_law=SteelLaw(mat))
            assert result['case']==label and result['L_m']==L and result['h_factor']==h and result['order']==order and result['tol']==tol
            job={'case':label,'material':mat,'name':name,'tag':tag,'result':result};jobs.append(job);by[label,name]=job
            write_json(ROOT/'study/validation_progress.json',{'jobs':jobs,'elapsed_s':time.perf_counter()-start});gc.collect()
    common={}
    for mat,prefix in MATERIALS:
        m,sig=model(mat)
        for label,p in params.items():common[label,mat]=evaluate_one(m,sig,mat,label,p)
        del m;gc.collect()
    checks=[];rows=[];extra=[]
    for label,p in params.items():
        stats=shape_metrics(p)
        for mat,prefix in MATERIALS:
            medium=by[label,prefix+'_medium'];fine=by[label,prefix+'_fine'];cm=common[label,mat]['metrics']['192'];fm=fine['result']['metrics']['192'];mm=medium['result']['metrics']['192']
            mesh=differences(arrays(medium['tag']),arrays(fine['tag']));shared=differences(arrays(fine['tag']),arrays(f'common_{label}_{mat}'))
            ch={'case':label,'material':mat,'medium_to_fine_RMS_change_ppm':fm['rms_ppm']-mm['rms_ppm'],'medium_to_fine_weighted_field_difference_RMS':mesh,
                'common_minus_independent_fine_RMS_ppm':cm['rms_ppm']-fm['rms_ppm'],'common_vs_independent_weighted_field_difference_RMS':shared,
                'fine_n96_to_n192_RMS_change_ppm':fm['rms_ppm']-fine['result']['metrics']['96']['rms_ppm'],'fine_n24_to_n192_RMS_change_ppm':fm['rms_ppm']-fine['result']['metrics']['24']['rms_ppm']}
            hpass=abs(ch['medium_to_fine_RMS_change_ppm'])<.01 and mesh['residual_ppm']<.02
            ch['original_medium_to_fine_gate_passed']=hpass
            other=abs(ch['common_minus_independent_fine_RMS_ppm'])<.02 and shared['residual_ppm']<.05 and abs(ch['fine_n96_to_n192_RMS_change_ppm'])<.01
            if not hpass and other:
                job,additional=extra_order(label,mat,prefix);jobs.append(job);extra.append(additional);ch['additional_order_check']=additional;hpass=additional['passed']
                write_json(ROOT/'study/order_refinement_progress.json',{'checks':extra,'elapsed_s':time.perf_counter()-start})
            ch['passed']=hpass and other;checks.append(ch)
            jb=(cm['rms_ppm']/100)**2
            rows.append({'case':label,'material':mat,**cm,**stats,'J_B':jb,'J_regularization':lam*stats['J_t'],'J_total':jb+lam*stats['J_t'],'fixed_lambda':lam,
                'active_bound_count':int(np.sum(abs(p)>4.5-1e-9)),'lower_bound_indices':np.flatnonzero(p<-4.5+1e-9).tolist(),'upper_bound_indices':np.flatnonzero(p>4.5-1e-9).tolist(),
                'gradient_constraint_active':abs(cm['gradient_T_m']-1e-10)<1e-7,'thickness_constraint_active':stats['min_thickness_mm']<1e-9,'ndof':common[label,mat]['ndof'],'reference_mesh_sha256':common[label,mat]['reference_mesh_sha256']})
        med=by[label,'primary_medium'];tight=by[label,'primary_tight'];large=by[label,'primary_large_domain'];terr=tight['result']['metrics']['192']['rms_ppm']-med['result']['metrics']['192']['rms_ppm'];derr=large['result']['metrics']['192']['rms_ppm']-med['result']['metrics']['192']['rms_ppm'];field=differences(arrays(med['tag']),arrays(large['tag']))
        checks.append({'case':label,'kind':'tolerance_and_air_domain','tol1e13_minus_tol1e11_RMS_ppm':terr,'L9p6_minus_L4p8_RMS_ppm':derr,'large_domain_weighted_field_difference_RMS':field,'passed':abs(terr)<.001 and abs(derr)<.01 and field['residual_ppm']<.02})
    assert len(set(v['reference_mesh_sha256'] for v in rows))==1
    assert all(v['gradient_T_m']<=1e-10 and v['min_thickness_mm']>0 for v in rows)
    primary={v['case']:v for v in rows if v['material']=='sensors2024'};flat=primary['flat_initial'];new=primary['optimized'];passed=all(v['passed'] for v in checks) and grad['passed']
    summary={'conditions':load(ROOT/'study/conditions.json'),'optimization':opt,'comparison_same_D25_H40_ROI':rows,'fixed_lambda':lam,'checks':checks,'additional_order_checks':extra,'validation_passed':passed,
        'final_gradient_validation':grad,'improvement':{'RMS_reduction_percent':100*(1-new['rms_ppm']/flat['rms_ppm']),'total_objective_reduction_percent':100*(1-new['J_total']/flat['J_total'])},
        'independent_jobs':jobs,'common_precision':[{'case':c,'material':m,'result':v} for (c,m),v in common.items()],
        'timing_s':{'validation_current_run':time.perf_counter()-start,'optimization':opt['timing_s'],'initial_project_preparation':load(ROOT/'verification/preparation.json')['wall_s']},
        'limitations':['Local constrained solution; no global-optimality proof.','Fine meshes validate forward results, not a fine-mesh reoptimization or strict stationarity proof.','Finite air boundary checked by enlargement; no Kelvin equivalence assumed.','Ma2015 is material sensitivity, not an uncertainty bound.']}
    write_json(ROOT/'study/final_summary.json',summary);print('VALIDATION COMPLETE',passed,rows,checks,flush=True)
    if not passed:raise RuntimeError('Numerical or gradient check failed; preserve results and diagnose')
if __name__=='__main__':main()
