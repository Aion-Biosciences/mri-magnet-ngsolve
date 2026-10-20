"""Retain failed lower-order checks and finish the comparison at common order five."""
from pathlib import Path
import gc,shutil,time
import numpy as np
import axisym as a
import common_precision as cp
from shape_adjoint import Model
from material_law import SteelLaw
from validate_h40 import arrays,differences
from run_h40 import load
from optimization_run import write_json
from gradient_h40 import final_gradient
ROOT=a.BASE

def physical(label,mat,prefix,order):
    tag=f'{label}_{prefix}_'+('extra_order' if order==5 else f'order{order}')
    saved=ROOT/'results'/tag/'result.json';original=a.geometry
    def fixed(case,L,h,boundary='finite',order=order):
        assert case.name==label and L==4.8 and h==.25 and boundary=='finite'
        ref=load(case/'reference.json');ref.update(kelvin_ri_m=None,kelvin_ro_m=None)
        return a.ng.Mesh(str(ROOT/'results'/f'{label}_{prefix}_fine'/'mesh.vol')),ref
    a.geometry=fixed
    try:result=load(saved) if saved.exists() else a.solve(label,L=4.8,h=.25,order=order,tol=1e-11,tag=tag,steel_law=SteelLaw(mat))
    finally:a.geometry=original
    assert result['order']==order and result['h_factor']==.25 and result['tol']==1e-11
    assert cp.signature(a.ng.Mesh(str(saved.parent/'mesh.vol')))==cp.signature(a.ng.Mesh(str(ROOT/'results'/f'{label}_{prefix}_fine'/'mesh.vol')))
    return {'case':label,'material':mat,'name':prefix+('_extra_order' if order==5 else f'_order{order}'),'tag':tag,'result':result}

def common_model(mat):
    original=a.geometry
    def fixed(case,L,h,boundary='finite',order=5):
        assert L==4.8 and h==.25 and order==5 and boundary=='finite'
        return a.ng.Mesh(str(cp.REF/'mesh.vol')),load(cp.REF/'reference.json')
    a.geometry=fixed
    try:m=Model(case_name='D100_H40_T8_ROI25_flat',h=.25,order=5,L=4.8,n=192,tol=1e-11,steel_law=SteelLaw(mat))
    finally:a.geometry=original
    sig=cp.signature(m.mesh);assert sig==load(cp.REF/'signature.json')['sha256']
    write_json(cp.REF/'signature_order5.json',{'sha256':sig,'ndof':m.fes.ndof,'order':5,'h':.25,'n':192,'L_m':4.8,'tol':1e-11})
    return m,sig

def common_evaluate(m,sig,mat,label,p):
    tag=f'common_p5_{label}_{mat}';dest=ROOT/'results'/tag
    if (dest/'result.json').exists():
        result=load(dest/'result.json');np.testing.assert_array_equal(result['p_mm'],p)
        assert result['order']==5 and result['reference_mesh_sha256']==sig
        return result
    ts=time.perf_counter()
    # Interpolate the matching saved lower-order reference solution as a Newton seed.
    fes4=a.ng.H1(m.mesh,order=4,dirichlet='outer');g4=a.ng.GridFunction(fes4)
    g4.Load(str(ROOT/'results'/f'common_{label}_{mat}'/'solution.sol'));m.g.Set(g4)
    metrics=m.solve(p,zero=False);br,bz,b,C,e=m.fields
    fitted,residual=a.fit_metrics(m.data,br,bz,C,40.)
    assert abs(fitted['rms_ppm']-metrics['rms_ppm'])<1e-7
    dest.mkdir();np.savez_compressed(dest/'field_192.npz',r_mm=m.data['r_mm'],z_mm=m.data['z_mm'],weight_mm3=m.data['weight_mm3'],Br_T=br,Bz_T=bz,Bmag_T=b,residual_ppm=residual)
    m.g.Save(str(dest/'solution.sol'))
    result={'case':label,'material':mat,'p_mm':p,'tag':tag,'reference_mesh_sha256':sig,'metrics':{'192':fitted},'model_metrics':metrics,'setup_s':m.setup_s,'wall_s':time.perf_counter()-ts,'h_factor':.25,'order':5,'L_m':4.8,'tol':1e-11,'ne':m.mesh.ne,'ndof':m.fes.ndof,'seed':'Matching saved order4 reference solution interpolated into order5; full nonlinear convergence required.','coordinate_convention':'Saved flat reference coordinates with nonlinear pullback; fixed ROI deformation zero.'}
    write_json(dest/'result.json',result);print('COMMON ORDER5',label,mat,fitted['rms_ppm'],result['wall_s'],flush=True)
    return result

def main():
    start=time.perf_counter();path=ROOT/'study/final_summary.json';archive=ROOT/'study/validation_before_order_refinement.json'
    if not archive.exists():shutil.copyfile(path,archive)
    s=load(archive);p=np.array(s['optimization']['selected_p_mm']);params={'flat_initial':np.zeros(10),'optimized':p}
    jobs=list(s['independent_jobs']);seen={j['tag'] for j in jobs};checks=[];common=[];rows=[];field_tags={};final_tags={};additional_failed=[]
    prior_elapsed=0.;prior_failure=ROOT/'verification/order6_refinement_failure.json';prior_diagnosis=ROOT/'verification/ma2015_order7_diagnosis.json'
    if prior_failure.exists():
        prior_elapsed+=load(prior_failure)['elapsed_s']
        if prior_diagnosis.exists():prior_elapsed+=load(prior_diagnosis)['wall_s']
    old_by={(v['case'],v['material']):v for v in s['comparison_same_D25_H40_ROI']}
    for mat,prefix in [('sensors2024','primary'),('ma2015','sensitivity')]:
        phys={}
        for label in params:
            p5=physical(label,mat,prefix,5);phys[label]=p5
            if p5['tag'] not in seen:jobs.append(p5);seen.add(p5['tag'])
            if label=='flat_initial':
                high=physical(label,mat,prefix,6);low=p5
                if high['tag'] not in seen:jobs.append(high);seen.add(high['tag'])
            else:
                high=p5;low=next(j for j in jobs if j['tag']==f'{label}_{prefix}_fine')
            delta=high['result']['metrics']['192']['rms_ppm']-low['result']['metrics']['192']['rms_ppm'];fd=differences(arrays(low['tag']),arrays(high['tag']))
            quad=high['result']['metrics']['192']['rms_ppm']-high['result']['metrics']['96']['rms_ppm']
            check={'case':label,'material':mat,'kind':'successive_order_convergence','old_order':low['result']['order'],'new_order':high['result']['order'],'high_minus_low_RMS_ppm':delta,'weighted_field_difference_RMS':fd,'n96_to_n192_RMS_ppm':quad,'passed':abs(delta)<.01 and fd['residual_ppm']<.02 and abs(quad)<.01}
            if label=='flat_initial' and mat=='ma2015' and not check['passed']:
                original_check=dict(check);additional_failed.append(original_check)
                p7=physical(label,mat,prefix,7)
                if p7['tag'] not in seen:jobs.append(p7);seen.add(p7['tag'])
                comparisons=[]
                for previous in [low,high]:
                    delta7=p7['result']['metrics']['192']['rms_ppm']-previous['result']['metrics']['192']['rms_ppm'];field7=differences(arrays(previous['tag']),arrays(p7['tag']))
                    comparisons.append({'old_order':previous['result']['order'],'new_order':7,'RMS_change_ppm':delta7,'weighted_field_difference_RMS':field7,'passed':abs(delta7)<.01 and field7['residual_ppm']<.02})
                quad7=p7['result']['metrics']['192']['rms_ppm']-p7['result']['metrics']['96']['rms_ppm']
                check={'case':label,'material':mat,'kind':'order7_resolution_of_borderline_order6_difference','original_order5_to6_check':original_check,'order7_comparisons':comparisons,'n96_to_n192_RMS_ppm':quad7,'passed':all(v['passed'] for v in comparisons) and abs(quad7)<.01}
            checks.append(check);write_json(ROOT/'study/high_order_progress.json',{'checks':checks,'elapsed_s':time.perf_counter()-start})
            print('ORDER CHECK',check,flush=True)
            if not check['passed']:raise RuntimeError('Higher-order convergence still failed; retain evidence and diagnose')
        if all((ROOT/'results'/f'common_p5_{label}_{mat}'/'result.json').exists() for label in params):m=None;sig=load(cp.REF/'signature_order5.json')['sha256']
        else:m,sig=common_model(mat)
        for label,param in params.items():
            result=common_evaluate(m,sig,mat,label,param);common.append({'case':label,'material':mat,'result':result});tag=result['tag'];field_tags[label+'_'+mat]=tag
            ind=phys[label];cm=result['metrics']['192'];im=ind['result']['metrics']['192'];fd=differences(arrays(ind['tag']),arrays(tag));delta=cm['rms_ppm']-im['rms_ppm']
            checks.append({'case':label,'material':mat,'kind':'common_vs_independent_order5','RMS_change_ppm':delta,'weighted_field_difference_RMS':fd,'passed':abs(delta)<.02 and fd['residual_ppm']<.05})
            row=dict(old_by[label,mat]);row.update(cm);row.update(J_B=(cm['rms_ppm']/100)**2,J_total=(cm['rms_ppm']/100)**2+row['J_regularization'],ndof=result['ndof'],reference_mesh_sha256=sig,final_order=5)
            rows.append(row);final_tags[label+'_'+mat]=ind['tag']
        del m;gc.collect()
    checks.extend(v for v in s['checks'] if v.get('kind')=='tolerance_and_air_domain')
    assert len({v['reference_mesh_sha256'] for v in rows})==1
    assert all(v['gradient_T_m']<=1e-10 and v['min_thickness_mm']>0 for v in rows)
    if not s['final_gradient_validation']['passed']:
        oldgrad=ROOT/'verification/final_gradient_before_step_refinement.json'
        if not oldgrad.exists():shutil.copyfile(ROOT/'verification/final_gradient_validation.json',oldgrad)
        s['final_gradient_validation']=final_gradient(p)
    prim={v['case']:v for v in rows if v['material']=='sensors2024'};flat=prim['flat_initial'];new=prim['optimized']
    s.update(comparison_same_D25_H40_ROI=rows,checks=checks,lower_order_checks_retained=s['checks']+additional_failed,independent_jobs=jobs,common_precision=common,final_common_field_tags=field_tags,final_physical_field_tags=final_tags,final_comparison_order=5)
    s['improvement']={'RMS_reduction_percent':100*(1-new['rms_ppm']/flat['rms_ppm']),'total_objective_reduction_percent':100*(1-new['J_total']/flat['J_total'])}
    s['validation_passed']=all(v['passed'] for v in checks) and s['final_gradient_validation']['passed']
    elapsed=time.perf_counter()-start;s['timing_s']['additional_order_and_gradient_refinement']=elapsed+prior_elapsed;s['timing_s']['prior_order_refinement_and_external_diagnosis_recorded_elapsed']=prior_elapsed;s['timing_s']['validation_current_run']+=elapsed+prior_elapsed
    write_json(path,s);print('REFINED VALIDATION COMPLETE',s['validation_passed'],rows,flush=True)
    if not s['validation_passed']:raise RuntimeError('Refined validation failed')
if __name__=='__main__':main()
