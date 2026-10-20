"""D35/H20 forward validation, adaptive order evidence, common precision, ROI quadrature."""
from datetime import datetime,timezone
import gc,time
import numpy as np
import axisym as a
from shape_adjoint import Model
from material_law import SteelLaw
from common_precision import signature
from run_h20 import load,make_case,CASE
from run_regularized import shape_metrics,weights,make_model
from gradient_h20 import final_gradient
from optimization_run import write_json
ROOT=a.BASE;MATERIALS=[('sensors2024','primary'),('ma2015','sensitivity')]
NS=(24,48,96,192,384)

def arrays(tag,n=192):
    with np.load(ROOT/'results'/tag/f'field_{n}.npz') as d:return {k:d[k] for k in d.files}
def differences(left,right):
    for k in ['r_mm','z_mm','weight_mm3']:np.testing.assert_array_equal(left[k],right[k])
    w=left['weight_mm3']/left['weight_mm3'].sum()
    return {k:float(np.sqrt(w@(right[k]-left[k])**2)) for k in ['Br_T','Bz_T','Bmag_T','residual_ppm']}
def complete(tag):return all((ROOT/'results'/tag/name).exists() for name in ['result.json','mesh.vol','solution.sol','field_192.npz','field_384.npz'])
def physical(label,mat,prefix,h=1.,order=3,tol=1e-11,L=4.8,name=None,fixed=False):
    name=name or f'{prefix}_order{order}';tag=f'{label}_{name}';original=a.geometry
    if fixed:
        def geometry(case,L,h,boundary='finite',order=order):
            assert case.name==label and L==4.8 and h==.25 and boundary=='finite'
            ref=load(case/'reference.json');ref.update(kelvin_ri_m=None,kelvin_ro_m=None)
            return a.ng.Mesh(str(ROOT/'results'/f'{label}_{prefix}_fine'/'mesh.vol')),ref
        a.geometry=geometry
    try:r=load(ROOT/'results'/tag/'result.json') if complete(tag) else a.solve(label,L=L,h=h,order=order,tol=tol,tag=tag,steel_law=SteelLaw(mat),sample_sizes=NS)
    finally:a.geometry=original
    assert r['case']==label and r['order']==order and r['h_factor']==h and r['tol']==tol and r['L_m']==L
    if fixed:assert signature(a.ng.Mesh(str(ROOT/'results'/tag/'mesh.vol')))==signature(a.ng.Mesh(str(ROOT/'results'/f'{label}_{prefix}_fine'/'mesh.vol')))
    return {'case':label,'material':mat,'name':name,'tag':tag,'result':r}

def field_on_ROI(m,n):
    d=np.genfromtxt(ROOT/'inputs'/CASE/f'femm_{n}.csv',names=True,delimiter=',');points=m.mesh(d['r_mm']*.001,d['z_mm']*.001)
    assert np.max(abs(np.asarray(m.disp(points))))==0
    v=np.asarray(m.Bp(m.g)(points));C=m.metrics['center_T'];fit,res=a.fit_metrics(d,v[:,0],v[:,1],C,20.)
    return fit,{'r_mm':d['r_mm'],'z_mm':d['z_mm'],'weight_mm3':d['weight_mm3'],'Br_T':v[:,0],'Bz_T':v[:,1],'Bmag_T':np.hypot(v[:,0],v[:,1]),'residual_ppm':res}
def air_token(L):return f'{L:g}'.replace('.','p')
def reference_dir(L):return ROOT/'results'/f'common_precision_reference_L{air_token(L)}'
def common_tag(L,order,label,mat):return f'common_L{air_token(L)}_p{order}_{label}_{mat}'
def common_model(mat,order,n,L):
    REF=reference_dir(L);requested_L=L
    if not (REF/'mesh.vol').exists():
        ts=time.perf_counter();mesh,ref=a.geometry(ROOT/'inputs'/CASE,L,.25,order=order);REF.mkdir(exist_ok=True);mesh.ngmesh.Save(str(REF/'mesh.vol'));write_json(REF/'reference.json',ref);write_json(REF/'generation.json',{'wall_s':time.perf_counter()-ts,'L_m':L});del mesh
    assert load(REF/'generation.json')['L_m']==L
    original=a.geometry;requested_order=order
    def geometry(case,L,h,boundary='finite',order=order):
        assert case.name==CASE and L==requested_L and h==.25 and order==requested_order and boundary=='finite'
        ref=load(REF/'reference.json');assert ref['H_mm']==20 and ref['ROI_D_mm']==35
        return a.ng.Mesh(str(REF/'mesh.vol')),ref
    a.geometry=geometry
    try:m=Model(case_name=CASE,h=.25,order=order,L=L,n=n,tol=1e-11,steel_law=SteelLaw(mat))
    finally:a.geometry=original
    sig=signature(m.mesh);write_json(REF/f'signature_order{order}.json',{'sha256':sig,'ndof':m.fes.ndof,'order':order,'h':.25,'n':n,'L_m':L,'tol':1e-11});return m,sig
def common_evaluate(m,seed,sig,mat,label,p,order,L):
    tag=common_tag(L,order,label,mat);dest=ROOT/'results'/tag
    if all((dest/name).exists() for name in ['result.json','solution.sol','field_192.npz','field_384.npz']):
        r=load(dest/'result.json');np.testing.assert_array_equal(r['p_mm'],p);assert r['reference_mesh_sha256']==sig and r['order']==order and r['L_m']==L;return r
    ts=time.perf_counter();seed_metrics=seed.solve(p,zero=True);m.g.Set(seed.g)
    probe=m.data[::max(1,len(m.data)//64)];sv=np.asarray(a.B(seed.g)(seed.mesh(probe['r_mm']*.001,probe['z_mm']*.001)));tv=np.asarray(a.B(m.g)(m.mesh(probe['r_mm']*.001,probe['z_mm']*.001)))
    transfer_error=float(np.max(abs(sv-tv))/np.max(abs(sv)));assert transfer_error<1e-9
    met=m.solve(p,zero=False)
    dest.mkdir(exist_ok=True);metrics={}
    for n in [192,384]:
        fit,data=field_on_ROI(m,n);metrics[str(n)]=fit;np.savez_compressed(dest/f'field_{n}.npz',**data)
    assert abs(metrics['192']['rms_ppm']-met['rms_ppm'])<1e-7
    m.g.Save(str(dest/'solution.sol'))
    r={'case':label,'material':mat,'p_mm':p,'tag':tag,'reference_mesh_sha256':sig,'metrics':metrics,'model_metrics':met,'setup_s':m.setup_s,'seed_setup_s':seed.setup_s,'seed_metrics':seed_metrics,'wall_s':time.perf_counter()-ts,'h_factor':.25,'order':order,'L_m':L,'tol':1e-11,'ne':m.mesh.ne,'ndof':m.fes.ndof,'seed':'Order3 solution on the identical fine reference mesh, same shape/material. Interpolated to final order, then fully reconverged.','coordinate_convention':'Flat reference mesh with nonlinear pullback; physical ROI displacement is exactly zero.'}
    r['seed_transfer_ROI_relative_error']=transfer_error
    write_json(dest/'result.json',r);print('COMMON',label,mat,order,metrics['192']['rms_ppm'],r['wall_s'],flush=True);return r

def _main(start,prior):
    opt=load(ROOT/'study/optimization_summary.json');assert opt['optimizer_success'];lam=weights()['30'];params={'flat_initial':np.zeros(10),'optimized':np.array(opt['selected_p_mm'])}
    jobs={};by={};retained=[];checks=[]
    def remember(job):
        jobs[job['tag']]=job;by[job['case'],job['name']]=job
        write_json(ROOT/'study/validation_progress.json',{'jobs':list(jobs.values()),'retained_checks':retained,'elapsed_s':time.perf_counter()-start})
        return job
    specs=[('sensors2024','primary',1.,3,1e-11,4.8,'coarse'),('sensors2024','primary',.5,4,1e-11,4.8,'medium'),('sensors2024','primary',.25,4,1e-11,4.8,'fine'),('ma2015','sensitivity',.5,4,1e-11,4.8,'medium'),('ma2015','sensitivity',.25,4,1e-11,4.8,'fine'),('sensors2024','primary',.5,4,1e-13,4.8,'tight'),('sensors2024','primary',.5,4,1e-11,9.6,'large_domain')]
    for label,p in params.items():
        make_case(label,p)
        for mat,prefix,h,order,tol,L,name in specs:remember(physical(label,mat,prefix,h,order,tol,L,prefix+'_'+name));gc.collect()
    def at_order(label,mat,prefix,order):
        if order==4:return by[label,prefix+'_fine']
        key=label,prefix+f'_order{order}'
        return by[key] if key in by else remember(physical(label,mat,prefix,h=.25,order=order,name=key[1],fixed=True))
    def compare(low,high,kind):
        delta=high['result']['metrics']['192']['rms_ppm']-low['result']['metrics']['192']['rms_ppm'];fd=differences(arrays(low['tag']),arrays(high['tag']))
        row={'case':low['case'],'material':low['material'],'kind':kind,'low_tag':low['tag'],'high_tag':high['tag'],'low_order':low['result']['order'],'high_order':high['result']['order'],'RMS_change_ppm':delta,'weighted_field_difference_RMS':fd,'passed':abs(delta)<.01 and fd['residual_ppm']<.02};retained.append(row);return row
    final_order=5;order_checks=[]
    while True:
        needed=final_order;current=[]
        for label in params:
            for mat,prefix in MATERIALS:
                medium=by[label,prefix+'_medium'];fine=by[label,prefix+'_fine'];hcheck=compare(medium,fine,'h_refinement')
                target=at_order(label,mat,prefix,final_order);previous=at_order(label,mat,prefix,final_order-1);pcheck=compare(previous,target,'order_refinement')
                evidence=[hcheck,pcheck];accepted=final_order==5 and hcheck['passed'] and pcheck['passed']
                if not accepted:
                    if final_order+1>8:raise RuntimeError('Order refinement beyond eight required; inspect retained evidence before changing mesh strategy')
                    higher=at_order(label,mat,prefix,final_order+1);c1=compare(target,higher,'next_order');evidence.append(c1);accepted=c1['passed']
                    if not accepted:
                        if final_order+2>8:raise RuntimeError('Order refinement beyond eight required; inspect retained evidence before changing mesh strategy')
                        highest=at_order(label,mat,prefix,final_order+2);c2=compare(higher,highest,'successive_higher_orders');c3=compare(target,highest,'target_vs_highest');evidence.extend([c2,c3]);accepted=c2['passed'] and c3['passed']
                        if not accepted:needed=max(needed,final_order+1)
                current.append({'case':label,'material':mat,'kind':'accepted_common_order_evidence','target_order':final_order,'evidence':evidence,'passed':accepted})
                write_json(ROOT/'study/order_refinement_progress.json',{'target_order':final_order,'needed_order':needed,'checks':current,'all_raw_checks':retained,'elapsed_s':time.perf_counter()-start})
                print('ORDER STATUS',label,mat,final_order,accepted,flush=True)
        if needed==final_order:order_checks=current;break
        final_order=needed;print('UPGRADE ALL FOUR COMMON COMPARISONS TO ORDER',final_order,flush=True)
    checks.extend(order_checks)
    # Preserve the original medium-mesh tests, then select one common air
    # domain using fine-order field differences for every shape/material.
    for label in params:
        med=by[label,'primary_medium'];tight=by[label,'primary_tight'];large=by[label,'primary_large_domain']
        terr=tight['result']['metrics']['192']['rms_ppm']-med['result']['metrics']['192']['rms_ppm']
        derr=large['result']['metrics']['192']['rms_ppm']-med['result']['metrics']['192']['rms_ppm']
        fd=differences(arrays(med['tag']),arrays(large['tag']))
        retained.append({'case':label,'material':'sensors2024','kind':'original_medium_air_domain','RMS_change_ppm':derr,'weighted_field_difference_RMS':fd,'passed':abs(derr)<.01 and fd['residual_ppm']<.02})
        test={'case':label,'kind':'nonlinear_tolerance','tol1e13_minus_tol1e11_RMS_ppm':terr,'original_medium_gate_passed':abs(terr)<.001}
        if abs(terr)>=.001:
            fine=at_order(label,'sensors2024','primary',final_order)
            tf=remember(physical(label,'sensors2024','primary',h=.25,order=final_order,tol=1e-13,name=f'primary_tight_fine_p{final_order}',fixed=True))
            terr=tf['result']['metrics']['192']['rms_ppm']-fine['result']['metrics']['192']['rms_ppm'];test['additional_fine_RMS_change_ppm']=terr
        test['passed']=abs(terr)<.001;checks.append(test)
    def at_domain(label,mat,prefix,L):
        if L==4.8:return at_order(label,mat,prefix,final_order)
        key=label,f'{prefix}_domain_L{air_token(L)}_p{final_order}'
        return by[key] if key in by else remember(physical(label,mat,prefix,h=.25,order=final_order,L=L,name=key[1]))
    final_L=4.8
    while True:
        domain_checks=[];enlarge=False
        for label in params:
            for mat,prefix in MATERIALS:
                low=at_domain(label,mat,prefix,final_L);high=at_domain(label,mat,prefix,2*final_L)
                row=compare(low,high,'fine_air_domain_doubling');row.update(L_m=final_L,larger_L_m=2*final_L)
                domain_checks.append(row)
                write_json(ROOT/'study/air_domain_progress.json',{'candidate_final_L_m':final_L,'checks':domain_checks,'raw_checks':retained})
                print('AIR DOMAIN STATUS',label,mat,final_L,row['RMS_change_ppm'],row['passed'],flush=True)
                if not row['passed']:enlarge=True;break
            if enlarge:break
        if not enlarge:checks.extend(domain_checks);break
        final_L*=2
        if final_L>76.8:raise RuntimeError('Air-domain convergence not established; inspect mesh and field evidence without relaxing the gate')
        print('ENLARGE ALL FOUR COMMON COMPARISONS TO L',final_L,flush=True)
    # The optional flat-common process writes only common fields. All earlier
    # checks above write independent physical meshes; join before sharing tags.
    if (ROOT/'study/flat_common_precompute_requested.json').exists():
        deadline=time.monotonic()+1200
        while not (ROOT/'study/flat_common_precompute_complete.json').exists():
            if time.monotonic()>deadline:raise RuntimeError('Flat common precompute incomplete; no competing common solve started')
            time.sleep(2)
    common=[];rows=[];field_tags={};physical_tags={}
    for mat,prefix in MATERIALS:
        cached=all((ROOT/'results'/common_tag(final_L,final_order,label,mat)/name).exists() for label in params for name in ['result.json','solution.sol','field_192.npz','field_384.npz'])
        if cached:m=seed=None;sig=load(reference_dir(final_L)/f'signature_order{final_order}.json')['sha256']
        else:
            m,sig=common_model(mat,final_order,192,final_L);seed,seed_sig=common_model(mat,3,24,final_L);assert sig==seed_sig
        for label,p in params.items():
            r=common_evaluate(m,seed,sig,mat,label,p,final_order,final_L);common.append({'case':label,'material':mat,'result':r});tag=r['tag'];field_tags[label+'_'+mat]=tag
            ind=at_domain(label,mat,prefix,final_L);physical_tags[label+'_'+mat]=ind['tag'];cm=r['metrics']['192'];im=ind['result']['metrics']['192'];fd=differences(arrays(ind['tag']),arrays(tag));delta=cm['rms_ppm']-im['rms_ppm']
            checks.append({'case':label,'material':mat,'kind':'common_vs_independent','RMS_change_ppm':delta,'weighted_field_difference_RMS':fd,'passed':abs(delta)<.02 and fd['residual_ppm']<.05})
            for source,result in [('common',r),('independent',ind['result'])]:
                dq=result['metrics']['384']['rms_ppm']-result['metrics']['192']['rms_ppm'];checks.append({'case':label,'material':mat,'kind':'expanded_ROI_quadrature_192_to_384','source':source,'RMS_change_ppm':dq,'passed':abs(dq)<.01})
            stats=shape_metrics(p);jb=(cm['rms_ppm']/100)**2
            rows.append({'case':label,'material':mat,**cm,**stats,'J_B':jb,'J_regularization':lam*stats['J_t'],'J_total':jb+lam*stats['J_t'],'fixed_lambda':lam,'active_bound_count':int(np.sum(abs(p)>4.5-1e-9)),'lower_bound_indices':np.flatnonzero(p<-4.5+1e-9).tolist(),'upper_bound_indices':np.flatnonzero(p>4.5-1e-9).tolist(),'gradient_constraint_active':abs(cm['gradient_T_m']-1e-10)<1e-7,'thickness_constraint_active':stats['min_thickness_mm']<1e-9,'ndof':r['ndof'],'reference_mesh_sha256':sig,'final_order':final_order,'final_air_L_m':final_L})
        del m,seed;gc.collect()
    # The expanded ROI is also checked on the actual optimization discretization.
    selected=params['optimized'];m=make_model(lam);base=m.solve(selected,zero=True);qrows=[]
    for n in NS:qrows.append({'n':n,**field_on_ROI(m.base,n)[0]})
    nq=load(ROOT/'study/numerical_settings.json')['optimization_n'];qerr=next(v['rms_ppm'] for v in qrows if v['n']==nq)-qrows[-1]['rms_ppm'];qcheck={'kind':'final_optimization_quadrature_vs_384','selected_n':nq,'rows':qrows,'RMS_change_ppm':qerr,'passed':abs(qerr)<.01};checks.append(qcheck);write_json(ROOT/'verification/final_optimization_quadrature.json',qcheck);del m;gc.collect()
    grad_path=ROOT/'verification/final_gradient_validation.json';grad_meta=ROOT/'verification/final_gradient_parameters.json'
    if grad_path.exists() and grad_meta.exists() and load(grad_path)['passed'] and load(grad_meta)=={'p_mm':selected.tolist(),'optimization_n':nq}:grad=load(grad_path)
    else:
        grad=final_gradient(selected);write_json(grad_meta,{'p_mm':selected,'optimization_n':nq})
    assert len({v['reference_mesh_sha256'] for v in rows})==1 and all(v['gradient_T_m']<=1e-10 and v['min_thickness_mm']>0 for v in rows)
    primary={v['case']:v for v in rows if v['material']=='sensors2024'};flat=primary['flat_initial'];new=primary['optimized'];passed=all(v['passed'] for v in checks) and grad['passed']
    summary={'conditions':load(ROOT/'study/conditions.json'),'optimization':opt,'comparison_same_D35_H20_ROI':rows,'fixed_lambda':lam,'checks':checks,'lower_order_checks_retained':retained,'validation_passed':passed,'final_gradient_validation':grad,'independent_jobs':list(jobs.values()),'common_precision':common,'final_common_field_tags':field_tags,'final_physical_field_tags':physical_tags,'final_comparison_order':final_order,'final_air_L_m':final_L,'final_comparison_n':192,'improvement':{'RMS_reduction_percent':100*(1-new['rms_ppm']/flat['rms_ppm']),'total_objective_reduction_percent':100*(1-new['J_total']/flat['J_total'])},'timing_s':{'validation_current_run':prior+time.perf_counter()-start,'optimization':opt['timing_s'],'initial_project_preparation':load(ROOT/'verification/preparation.json')['wall_s'],'initial_quadrature':load(ROOT/'verification/initial_quadrature.json')['wall_s']},'limitations':['Local constrained solution; no global-optimality proof.','Fine meshes validate forward results, not fine-mesh reoptimization or strict stationarity.','Finite air enlargement is checked; no unconditional Kelvin equivalence.','Ma2015 is material sensitivity, not a verified lot uncertainty interval.']}
    summary['initial_quadrature']=load(ROOT/'verification/initial_quadrature.json')
    precompute_path=ROOT/'study/flat_precompute_complete.json'
    summary['timing_s']['flat_precompute_overlapping_optimization']=load(precompute_path)['wall_s'] if precompute_path.exists() else 0.
    began=datetime.fromisoformat(load(ROOT/'study/execution_start.json')['utc'])
    summary['timing_s']['elapsed_from_execution_start_to_validation_complete']=(datetime.now(timezone.utc)-began).total_seconds()
    write_json(ROOT/'study/final_summary.json',summary);print('VALIDATION COMPLETE',passed,rows,flush=True)
    if not passed:raise RuntimeError('Validation gate failed. Preserve evidence and diagnose without relaxing criteria.')
def main():
    path=ROOT/'study/validation_attempts.json';attempts=load(path) if path.exists() else [];prior=sum(v['wall_s'] for v in attempts);start=time.perf_counter();status='failed';error=None
    try:_main(start,prior);status='completed'
    except Exception as exc:error=repr(exc);raise
    finally:attempts.append({'utc':datetime.now(timezone.utc).isoformat(),'status':status,'error':error,'wall_s':time.perf_counter()-start});write_json(path,attempts)
if __name__=='__main__':main()
