from pathlib import Path
"""D50/H18 forward validation, adaptive order evidence, common precision, ROI quadrature."""
from datetime import datetime,timezone
import gc,time
import numpy as np
import axisym as a
from shape_adjoint import Model
from material_law import SteelLaw
from common_precision import signature
from run_d50_h18 import load,make_case,CASE
from run_regularized import shape_metrics,weights,make_model
from gradient_d50_h18 import final_gradient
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
def physical(label,mat,prefix,h=.25,order=5,tol=1e-11,L=9.6,name=None,fixed_tag=None):
    name=name or f'{prefix}_order{order}';tag=f'{label}_{name}';dest=ROOT/'results'/tag;original=a.geometry
    used_ref=load(ROOT/'inputs'/label/'reference.json');used_ref['mesh_refinement_H_mm']=used_ref['H_mm']
    if fixed_tag:
        fixed=ROOT/'results'/fixed_tag;used_ref=load(fixed/'mesh_reference.json');requested_L=L
        fixed_result=load(fixed/'result.json')
        for key in ['kelvin_ri_m','kelvin_ro_m']:used_ref[key]=fixed_result[key]
        def geometry(case,L,h,boundary='finite',order=order):
            assert case.name==label and L==requested_L and h==fixed_result['h_factor'] and boundary=='finite'
            return a.ng.Mesh(str(fixed/'mesh.vol')),dict(used_ref)
        a.geometry=geometry
    try:r=load(dest/'result.json') if complete(tag) else a.solve(label,L=L,h=h,order=order,tol=tol,tag=tag,steel_law=SteelLaw(mat),sample_sizes=NS)
    finally:a.geometry=original
    assert r['case']==label and r['order']==order and r['h_factor']==h and r['tol']==tol and r['L_m']==L
    if fixed_tag:assert signature(a.ng.Mesh(str(dest/'mesh.vol')))==signature(a.ng.Mesh(str(fixed/'mesh.vol')))
    r.update(evaluation_ROI_D_mm=50,evaluation_H_mm=18,mesh_ROI_D_mm=used_ref['ROI_D_mm'],mesh_refinement_H_mm=used_ref['mesh_refinement_H_mm']);write_json(dest/'result.json',r);write_json(dest/'mesh_reference.json',used_ref)
    return {'case':label,'material':mat,'name':name,'tag':tag,'result':r,'reused_previous_study':bool(r.get('reused_field_solution',False))}

def reuse_physical(label,mat,prefix,suffix):
    import copy,hashlib,shutil
    name=prefix+'_'+suffix;tag=label+'_'+name;dest=ROOT/'results'/tag
    if complete(tag):
        r=load(dest/'result.json');assert r['evaluation_ROI_D_mm']==50 and r['case']==label
        return {'case':label,'material':mat,'name':name,'tag':tag,'result':r,'reused_previous_study':bool(r.get('reused_field_solution',False))}
    source=Path(load(ROOT/'baseline/previous_D45.json')['source_project']);oldlabel='flat_initial' if label=='flat_initial' else 'optimized';oldtag=oldlabel+'_'+name;old=source/'results'/oldtag
    if oldlabel=='optimized' and suffix=='domain_L9p6_p5':oldtag=oldlabel+'_'+prefix+'_order5';old=source/'results'/oldtag
    if not all((old/n).exists() for n in ['result.json','mesh.vol','solution.sol']):return None
    start=time.perf_counter();r=copy.deepcopy(load(old/'result.json'))
    assert not oldtag.startswith('common') and 'reference_mesh_sha256' not in r and r['boundary']=='finite'
    assert r['material']['steel_override']['id']==mat
    newprofile=np.genfromtxt(ROOT/'inputs'/label/'profile.csv',names=True,delimiter=',');oldprofile=np.genfromtxt(source/'inputs'/oldlabel/'profile.csv',names=True,delimiter=',')
    for key in newprofile.dtype.names:np.testing.assert_allclose(newprofile[key],oldprofile[key],rtol=0,atol=1e-13)
    oldref=load(source/'inputs'/oldlabel/'reference.json');newref=load(ROOT/'inputs'/label/'reference.json')
    meshref=load(old/'mesh_reference.json') if (old/'mesh_reference.json').exists() else dict(oldref)
    meshref['mesh_refinement_H_mm']=meshref.get('mesh_refinement_H_mm',meshref['H_mm']);meshref['H_mm']=newref['H_mm']
    meshref['mesh_ROI_D_mm']=r.get('mesh_ROI_D_mm',meshref['ROI_D_mm']);meshref['evaluation_ROI_D_mm']=50
    for key in ['radius_mm','initial_pole_thickness_mm','magnet_thickness_mm']:assert oldref[key]==newref[key]
    expected=load(ROOT/'verification/protected_sources_before.json')[0]['files'];digests={}
    dest.mkdir(exist_ok=True)
    for n in ['result.json','mesh.vol','solution.sol']:
        path=old/n;sha=hashlib.sha256(path.read_bytes()).hexdigest();assert sha==expected[str(path.relative_to(source))];digests[n]=sha
        if n!='result.json':shutil.copyfile(path,dest/n)
    mesh=a.ng.Mesh(str(dest/'mesh.vol'));fes=a.ng.H1(mesh,order=r['order'],dirichlet='outer');g=a.ng.GridFunction(fes);g.Load(str(dest/'solution.sol'))
    C=float(np.linalg.norm(a.B(g)(mesh(0,newref['H_mm']*.001))))
    r['source_axis_probe']=r.get('axis_probe');r['source_center_T']=r['metrics']['192']['center_T'];r['source_evaluation_H_mm']=oldref['H_mm'];r['center_evaluation_z_m']=newref['H_mm']*.001
    r['axis_probe']=[{'r_m':rr,'B':list(a.B(g)(mesh(rr,newref['H_mm']*.001)))} for rr in [0,1e-8,1e-7,1e-6,1e-5]]
    metrics={}
    for n in NS:
        d=np.genfromtxt(ROOT/'inputs'/CASE/f'femm_{n}.csv',names=True,delimiter=',');v=np.asarray(a.B(g)(mesh(d['r_mm']*.001,d['z_mm']*.001)));fit,res=a.fit_metrics(d,v[:,0],v[:,1],C,18.)
        metrics[str(n)]=fit;np.savez_compressed(dest/f'field_{n}.npz',r_mm=d['r_mm'],z_mm=d['z_mm'],weight_mm3=d['weight_mm3'],Br_T=v[:,0],Bz_T=v[:,1],Bmag_T=np.hypot(v[:,0],v[:,1]),residual_ppm=res)
    r.update(case=label,metrics=metrics,evaluation_ROI_D_mm=50,mesh_ROI_D_mm=meshref['mesh_ROI_D_mm'],evaluation_H_mm=18,mesh_refinement_H_mm=meshref['mesh_refinement_H_mm'],reused_field_solution=True,source_project=str(source),source_tag=oldtag,source_file_sha256=digests,current_reuse_wall_s=time.perf_counter()-start)
    write_json(dest/'mesh_reference.json',meshref);write_json(dest/'result.json',r)
    print('REEVALUATED SAVED PHYSICAL FIELD',label,mat,suffix,metrics['192']['rms_ppm'],flush=True);del g,fes,mesh;gc.collect()
    return {'case':label,'material':mat,'name':name,'tag':tag,'result':r,'reused_previous_study':bool(r.get('reused_field_solution',False))}

def known_params():return {'flat_initial':np.zeros(10),'previous_D45':np.asarray(load(ROOT/'baseline/previous_D45.json')['p_mm'])}
def prepare_known_shapes(remember):
    for label,p in known_params().items():
        make_case(label,p)
        for mat,prefix in MATERIALS:
            for suffix,h,order in [('medium',.5,4),('fine',.25,4),('order5',.25,5)]:
                job=reuse_physical(label,mat,prefix,suffix)
                if job is None:job=physical(label,mat,prefix,h=h,order=order,L=4.8,name=prefix+'_'+suffix,fixed_tag=label+'_'+prefix+'_fine' if order==5 else None)
                remember(job)
            for order in [6,7]:
                job=reuse_physical(label,mat,prefix,f'order{order}')
                if job is not None:remember(job)
            for L in [9.6,19.2]:
                suffix=f'domain_L{air_token(L)}_p5';job=reuse_physical(label,mat,prefix,suffix)
                if job is None:job=physical(label,mat,prefix,L=L,name=prefix+'_'+suffix)
                remember(job)
        job=reuse_physical(label,'sensors2024','primary','tight')
        if job is None:job=physical(label,'sensors2024','primary',h=.5,order=4,L=4.8,tol=1e-13,name='primary_tight')
        remember(job)

def field_on_ROI(m,n):
    d=np.genfromtxt(ROOT/'inputs'/CASE/f'femm_{n}.csv',names=True,delimiter=',');points=m.mesh(d['r_mm']*.001,d['z_mm']*.001)
    assert np.max(abs(np.asarray(m.disp(points))))==0
    v=np.asarray(m.Bp(m.g)(points));C=m.metrics['center_T'];fit,res=a.fit_metrics(d,v[:,0],v[:,1],C,18.)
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
        ref=load(REF/'reference.json');assert ref['H_mm']==18 and ref['ROI_D_mm']==50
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
    opt=load(ROOT/'study/optimization_summary.json');assert opt['optimizer_success'];lam=weights()['30'];params=known_params();params['optimized']=np.asarray(opt['selected_p_mm'])
    jobs={};by={};retained=[];checks=[]
    def remember(job):
        jobs[job['tag']]=job;by[job['case'],job['name']]=job
        write_json(ROOT/'study/validation_progress.json',{'jobs':list(jobs.values()),'retained_checks':retained,'elapsed_s':time.perf_counter()-start});return job
    prepare_known_shapes(remember)
    make_case('optimized',params['optimized'])
    for mat,prefix in MATERIALS:
        for suffix,h in [('medium',.5),('fine',.25)]:remember(physical('optimized',mat,prefix,h=h,order=4,L=9.6,name=prefix+'_'+suffix));gc.collect()
    remember(physical('optimized','sensors2024','primary',h=.5,order=4,L=9.6,tol=1e-13,name='primary_tight'))
    def at_order(label,mat,prefix,order):
        if order==4:return by[label,prefix+'_fine']
        key=label,prefix+f'_order{order}'
        if key in by:return by[key]
        L=by[label,prefix+'_fine']['result']['L_m']
        return remember(physical(label,mat,prefix,order=order,L=L,name=key[1],fixed_tag=label+'_'+prefix+'_fine'))
    def compare(low,high,kind):
        delta=high['result']['metrics']['192']['rms_ppm']-low['result']['metrics']['192']['rms_ppm'];fd=differences(arrays(low['tag']),arrays(high['tag']))
        row={'case':low['case'],'material':low['material'],'kind':kind,'low_tag':low['tag'],'high_tag':high['tag'],'low_order':low['result']['order'],'high_order':high['result']['order'],'RMS_change_ppm':delta,'weighted_field_difference_RMS':fd,'passed':abs(delta)<.01 and fd['residual_ppm']<.02};retained.append(row);return row
    final_order=5
    while True:
        needed=final_order;current=[]
        for label in params:
            for mat,prefix in MATERIALS:
                hc=compare(by[label,prefix+'_medium'],by[label,prefix+'_fine'],'h_refinement')
                target=at_order(label,mat,prefix,final_order);pc=compare(at_order(label,mat,prefix,final_order-1),target,'order_refinement');evidence=[hc,pc];accepted=final_order==5 and hc['passed'] and pc['passed']
                if not accepted:
                    if final_order+1>8:raise RuntimeError('Further numerical diagnosis required beyond tested order range')
                    higher=at_order(label,mat,prefix,final_order+1);c1=compare(target,higher,'next_order');evidence.append(c1);accepted=c1['passed']
                    if not accepted:
                        if final_order+2>8:raise RuntimeError('Further numerical diagnosis required beyond tested order range')
                        highest=at_order(label,mat,prefix,final_order+2);c2=compare(higher,highest,'successive_higher_orders');c3=compare(target,highest,'target_vs_highest');evidence.extend([c2,c3]);accepted=c2['passed'] and c3['passed']
                        if not accepted:needed=max(needed,final_order+1)
                current.append({'case':label,'material':mat,'kind':'accepted_common_order_evidence','target_order':final_order,'evidence':evidence,'passed':accepted})
                write_json(ROOT/'study/order_refinement_progress.json',{'target_order':final_order,'needed_order':needed,'checks':current,'all_raw_checks':retained});print('ORDER STATUS',label,mat,final_order,accepted,flush=True)
        if needed==final_order:checks.extend(current);break
        final_order=needed
    for label in params:
        med=by[label,'primary_medium'];tight=by[label,'primary_tight'];dt=tight['result']['metrics']['192']['rms_ppm']-med['result']['metrics']['192']['rms_ppm']
        test={'case':label,'kind':'nonlinear_tolerance','RMS_change_ppm':dt,'original_medium_gate_passed':abs(dt)<.001}
        if abs(dt)>=.001:
            fine=at_order(label,'sensors2024','primary',final_order);tf=remember(physical(label,'sensors2024','primary',order=final_order,L=fine['result']['L_m'],tol=1e-13,name=f'primary_tight_p{final_order}',fixed_tag=label+'_primary_fine'));dt=tf['result']['metrics']['192']['rms_ppm']-fine['result']['metrics']['192']['rms_ppm'];test['additional_fine_RMS_change_ppm']=dt
        test['passed']=abs(dt)<.001;checks.append(test)
    def at_domain(label,mat,prefix,L):
        if label=='optimized' and L==9.6:return at_order(label,mat,prefix,final_order)
        key=label,f'{prefix}_domain_L{air_token(L)}_p{final_order}'
        return by[key] if key in by else remember(physical(label,mat,prefix,L=L,order=final_order,name=key[1]))
    final_L=9.6
    while True:
        domain=[];enlarge=False
        for label in params:
            for mat,prefix in MATERIALS:
                row=compare(at_domain(label,mat,prefix,final_L),at_domain(label,mat,prefix,2*final_L),'fine_air_domain_doubling');row.update(L_m=final_L,larger_L_m=2*final_L);domain.append(row)
                write_json(ROOT/'study/air_domain_progress.json',{'candidate_final_L_m':final_L,'checks':domain,'raw_checks':retained});print('AIR DOMAIN STATUS',label,mat,final_L,row['RMS_change_ppm'],row['passed'],flush=True)
                if not row['passed']:enlarge=True;break
            if enlarge:break
        if not enlarge:checks.extend(domain);break
        final_L*=2
        if final_L>76.8:raise RuntimeError('Air-domain convergence unresolved; retain evidence and diagnose')
    common=[];rows=[];field_tags={};physical_tags={}
    for mat,prefix in MATERIALS:
        cached=all((ROOT/'results'/common_tag(final_L,final_order,label,mat)/name).exists() for label in params for name in ['result.json','solution.sol','field_192.npz','field_384.npz'])
        if cached:m=seed=None;sig=load(reference_dir(final_L)/f'signature_order{final_order}.json')['sha256']
        else:m,sig=common_model(mat,final_order,192,final_L);seed,ssig=common_model(mat,3,24,final_L);assert sig==ssig
        for label,p in params.items():
            r=common_evaluate(m,seed,sig,mat,label,p,final_order,final_L);common.append({'case':label,'material':mat,'result':r});tag=r['tag'];field_tags[label+'_'+mat]=tag
            ind=at_domain(label,mat,prefix,final_L);cm=r['metrics']['192'];im=ind['result']['metrics']['192'];fd=differences(arrays(ind['tag']),arrays(tag));delta=cm['rms_ppm']-im['rms_ppm']
            test={'case':label,'material':mat,'kind':'common_vs_independent','RMS_change_ppm':delta,'weighted_field_difference_RMS':fd,'passed':abs(delta)<.02 and fd['residual_ppm']<.05}
            if not test['passed'] and ind.get('reused_previous_study'):
                retained.append(dict(test,kind='previous_ROI_mesh_vs_new_D50_common'))
                name=f'{prefix}_D50refined_L{air_token(final_L)}_p{final_order}';ind=remember(physical(label,mat,prefix,L=final_L,order=final_order,name=name));im=ind['result']['metrics']['192'];fd=differences(arrays(ind['tag']),arrays(tag));delta=cm['rms_ppm']-im['rms_ppm']
                test.update(RMS_change_ppm=delta,weighted_field_difference_RMS=fd,passed=abs(delta)<.02 and fd['residual_ppm']<.05,additional_D50_refined_independent_mesh=True)
                larger=remember(physical(label,mat,prefix,L=2*final_L,order=final_order,name=f'{prefix}_D50refined_L{air_token(2*final_L)}_p{final_order}'));checks.append(compare(ind,larger,'D50_refined_air_domain'))
            checks.append(test);physical_tags[label+'_'+mat]=ind['tag']
            for source,result in [('common',r),('independent',ind['result'])]:
                dq=result['metrics']['384']['rms_ppm']-result['metrics']['192']['rms_ppm'];checks.append({'case':label,'material':mat,'kind':'expanded_ROI_quadrature_192_to_384','source':source,'RMS_change_ppm':dq,'passed':abs(dq)<.01})
            stats=shape_metrics(p);jb=(cm['rms_ppm']/100)**2;rows.append({'case':label,'material':mat,**cm,**stats,'J_B':jb,'J_regularization':lam*stats['J_t'],'J_total':jb+lam*stats['J_t'],'fixed_lambda':lam,'active_bound_count':int(np.sum(abs(p)>4.5-1e-9)),'lower_bound_indices':np.flatnonzero(p<-4.5+1e-9).tolist(),'upper_bound_indices':np.flatnonzero(p>4.5-1e-9).tolist(),'gradient_constraint_active':abs(cm['gradient_T_m']-1e-10)<1e-7,'thickness_constraint_active':stats['min_thickness_mm']<1e-9,'ndof':r['ndof'],'reference_mesh_sha256':sig,'final_order':final_order,'final_air_L_m':final_L})
        del m,seed;gc.collect()
    selected=params['optimized'];m=make_model(lam);m.solve(selected,zero=True);qrows=[{'n':n,**field_on_ROI(m.base,n)[0]} for n in NS];nq=load(ROOT/'study/numerical_settings.json')['optimization_n'];qerr=next(v['rms_ppm'] for v in qrows if v['n']==nq)-qrows[-1]['rms_ppm']
    qc={'kind':'final_optimization_quadrature_vs_384','selected_n':nq,'rows':qrows,'RMS_change_ppm':qerr,'passed':abs(qerr)<.01};checks.append(qc);write_json(ROOT/'verification/final_optimization_quadrature.json',qc);del m;gc.collect()
    gp=ROOT/'verification/final_gradient_validation.json';gm=ROOT/'verification/final_gradient_parameters.json';meta={'p_mm':selected.tolist(),'optimization_n':nq}
    if gp.exists() and gm.exists() and load(gp)['passed'] and load(gm)==meta:grad=load(gp)
    else:grad=final_gradient(selected);write_json(gm,meta)
    assert len({v['reference_mesh_sha256'] for v in rows})==1 and all(v['gradient_T_m']<=1e-10 and v['min_thickness_mm']>0 for v in rows)
    primary={v['case']:v for v in rows if v['material']=='sensors2024'};flat=primary['flat_initial'];old=primary['previous_D45'];new=primary['optimized'];passed=all(v['passed'] for v in checks) and grad['passed']
    timing={'validation_current_run':prior+time.perf_counter()-start,'optimization':opt['timing_s'],'initial_project_preparation':load(ROOT/'verification/preparation.json')['wall_s'],'initial_quadrature':load(ROOT/'verification/initial_quadrature.json')['wall_s']}
    timing['execution_policy']='All heavy solves are sequential, one NGSolve/BLAS thread, below-normal process priority.'
    timing['elapsed_from_execution_start_to_validation_complete']=(datetime.now(timezone.utc)-datetime.fromisoformat(load(ROOT/'study/execution_start.json')['utc'])).total_seconds()
    summary={'conditions':load(ROOT/'study/conditions.json'),'optimization':opt,'comparison_same_D50_H18_ROI':rows,'fixed_lambda':lam,'checks':checks,'lower_order_checks_retained':retained,'validation_passed':passed,'final_gradient_validation':grad,'independent_jobs':list(jobs.values()),'common_precision':common,'final_common_field_tags':field_tags,'final_physical_field_tags':physical_tags,'final_comparison_order':final_order,'final_air_L_m':final_L,'final_comparison_n':192,'improvement':{'RMS_reduction_from_flat_percent':100*(1-new['rms_ppm']/flat['rms_ppm']),'RMS_reduction_from_previous_D45_on_D50_percent':100*(1-new['rms_ppm']/old['rms_ppm']),'total_objective_reduction_from_flat_percent':100*(1-new['J_total']/flat['J_total']),'total_objective_reduction_from_previous_D45_on_D50_percent':100*(1-new['J_total']/old['J_total'])},'timing_s':timing,'initial_quadrature':load(ROOT/'verification/initial_quadrature.json'),'limitations':['Local constrained solution; no global optimum proof.','Final fine analysis is forward validation, not fine-mesh reoptimization or stationarity.','Saved D45/H20 physical fields are reevaluated at D50/H18 points, including the new center normalization and axis probes; source ROI metrics are never reused.','Finite-air doubling is checked; no unconditional Kelvin equivalence.','Ma2015 is material sensitivity, not matched-lot uncertainty bounds.']}
    write_json(ROOT/'study/final_summary.json',summary);print('VALIDATION COMPLETE',passed,[(v['case'],v['material'],v['rms_ppm']) for v in rows],flush=True)
    if not passed:raise RuntimeError('Validation gate failed; preserve evidence and diagnose without relaxing criteria')
def main():
    path=ROOT/'study/validation_attempts.json';attempts=load(path) if path.exists() else [];prior=sum(v['wall_s'] for v in attempts);start=time.perf_counter();status='failed';error=None
    try:_main(start,prior);status='completed'
    except Exception as exc:error=repr(exc);raise
    finally:attempts.append({'utc':datetime.now(timezone.utc).isoformat(),'status':status,'error':error,'wall_s':time.perf_counter()-start});write_json(path,attempts)
if __name__=='__main__':main()
