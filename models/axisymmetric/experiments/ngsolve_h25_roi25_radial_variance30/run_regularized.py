"""Sequential phase driver. Phase 30 requires a recorded phase-10 report gate."""
from pathlib import Path
import json,csv,time,shutil,sys
import numpy as np
import axisym as a
from shape_adjoint import Model,face_map
from radial_regularization import RegularizedModel,RadialThicknessVariance
from material_law import SteelLaw
from optimization_run import write_json
from optimize_small import run

ROOT=a.BASE;CASE='D100_H25_T8_ROI25_flat'
def load(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def weights():
    with (ROOT/'calibration/lambda_candidates.csv').open(encoding='utf-8-sig') as f:
        return {str(int(float(r['regularizer_percent_of_current_JB']))):float(r['lambda_dimensionless']) for r in csv.DictReader(f)}
def make_model(weight):return RegularizedModel(Model(case_name=CASE,L=4.8,h=1,order=3,n=24,tol=1e-11,steel_law=SteelLaw('sensors2024')),weight)
def shape_metrics(p):
    u,M=face_map();return RadialThicknessVariance(50*u,M,-8).evaluate(p)[0]
def projected(g,p):
    g=np.array(g,copy=True);p=np.asarray(p);g[(p<-4.5+1e-9)&(g>0)]=0;g[(p>4.5-1e-9)&(g<0)]=0;return g
def validate():
    start=time.perf_counter();p=np.array(load(ROOT/'baseline/selected_candidate.json')['p_mm'])*.8
    # Interior validation stays within the unchanged coefficient box.
    m=make_model(weights()['30']);base=m.solve(p,zero=True);vec=m.g.vec.FV().NumPy().copy();gr,tm=m.adjoints();rows=[]
    directions=[np.eye(10)[j] for j in [0,1,4,9]]
    rng=np.random.default_rng(251030);directions += [v/np.linalg.norm(v) for v in rng.normal(size=(2,10))]
    for i,d in enumerate(directions):
        for eps in ([.005,.0025] if i>=4 else [.0025]):
            m.g.vec.FV().NumPy()[:]=vec;plus=m.solve(p+eps*d)
            m.g.vec.FV().NumPy()[:]=vec;minus=m.solve(p-eps*d)
            row={'direction':i,'step_mm':eps,'vector':d.tolist()}
            for key in ['J','J_B','J_t','center_T','gradient_T_m']:
                ad=float(np.asarray(gr[key])@d);fd=(plus[key]-minus[key])/(2*eps)
                row[key]={'adjoint':ad,'central_difference':fd,'relative_error':abs(fd-ad)/max(abs(ad),1e-10),'absolute_error':abs(fd-ad)}
            rows.append(row);print('VALIDATE',i,eps,row['J']['relative_error'],flush=True)
    out={'base':base,'p_mm':p.tolist(),'gradient':gr,'rows':rows,'wall_s':time.perf_counter()-start,'adjoint_timing':tm,'weight':weights()['30']}
    write_json(ROOT/'verification/combined_gradient_validation.json',out)
    assert max(r['J']['relative_error'] for r in rows)<1e-3
    assert max(r['J_t']['absolute_error'] for r in rows)<1e-8
    print('GRADIENT VALIDATION PASSED',out['wall_s'],flush=True)
def make_case(label,p):
    case=ROOT/'inputs'/label;case.mkdir(exist_ok=False);source=ROOT/'inputs'/CASE
    for name in ['initial_model.fem','femm_24.csv','femm_96.csv','femm_192.csv']:shutil.copyfile(source/name,case/name)
    ref=load(source/'reference.json');ref.update(name=label,provenance='Independent remesh of radial-variance regularized candidate; physical dimensions and fixed ROI unchanged.');write_json(case/'reference.json',ref)
    u,M=face_map();np.savetxt(case/'profile.csv',np.c_[50*u,M@p],delimiter=',',header='r_mm,front_z_mm',comments='',fmt='%.17g')
    write_json(case/'coefficients.json',{'p_mm':p})
def execute(phase):
    phase=str(phase)
    if phase not in ['10','30']:raise ValueError(phase)
    lam=weights()[phase];start=time.perf_counter();folder=ROOT/'study'/('phase'+phase)
    if phase=='10':initial=np.array(load(ROOT/'baseline/selected_candidate.json')['p_mm']);origin='latest unregularized selected H25 solution'
    else:
        gate=ROOT/'study/phase10_reported.json'
        if not gate.exists():raise RuntimeError('Phase 10 must be validated and reported before phase 30')
        previous=load(ROOT/'study/phase10/phase_summary.json')
        if not previous['validation_passed'] or not previous['optimizer_success']:raise RuntimeError('Phase 10 incomplete')
        initial=np.array(previous['selected_p_mm']);origin='completed phase10 best feasible total-objective shape'
    opt=run('adjoint',maxiter=120,initial_p=initial,output_dir=folder,model_factory=lambda:make_model(lam),trust_box=(-4.5,4.5),validation_path=ROOT/'verification/combined_gradient_validation.json',radius_mm=50,H_mm=25,initial_thickness_mm=8)
    if not opt['optimizer_success']:raise RuntimeError('Optimizer did not report convergence; do not start next phase')
    best=load(folder/'best_feasible.json');p=np.array(best['p_mm'])
    if best['metrics']['J']>opt['final']['J']+1e-10:raise AssertionError('Best feasible total-objective selection inconsistent')
    opt['settings'].update(objective='J_total=J_B+fixed_lambda*exact_uniform_radial_thickness_variance/(1mm)^2',fixed_lambda=lam,RMS_threshold_stop=False,ftol=1e-9,initial_source=origin)
    write_json(folder/'result.json',opt)
    stats=shape_metrics(p);case='regularized_'+phase;make_case(case,p)
    m=make_model(lam);metrics=m.solve(p,zero=True);gradient,timing=m.adjoints()
    station={'p_mm':p.tolist(),'metrics':metrics,'gradient':gradient,'timing':timing,'projected_gradient_inf_per_mm':float(abs(projected(gradient['J'],p)).max()),'active_bound_count':int(np.sum(abs(p)>4.5-1e-9))}
    write_json(folder/'stationarity.json',station);del m
    jobs=[];validation_start=time.perf_counter()
    specifications=[('sensors2024',1.,3,1e-11,'primary_coarse'),('sensors2024',.5,4,1e-11,'primary_medium'),('sensors2024',.25,4,1e-11,'primary_fine'),('ma2015',.5,4,1e-11,'sensitivity_medium'),('ma2015',.25,4,1e-11,'sensitivity_fine'),('sensors2024',.5,4,1e-13,'primary_tight')]
    for mat,h,order,tol,name in specifications:
        tag=f'phase{phase}_{name}';result=a.solve(case,L=4.8,h=h,order=order,tol=tol,tag=tag,steel_law=SteelLaw(mat))
        jobs.append({'material':mat,'name':name,'tag':tag,'result':result});write_json(folder/'validation.json',{'jobs':jobs,'wall_s':time.perf_counter()-validation_start})
    fine=next(j['result'] for j in jobs if j['name']=='primary_fine')['metrics']['192']
    medium=next(j['result'] for j in jobs if j['name']=='primary_medium')['metrics']['192']
    tight=next(j['result'] for j in jobs if j['name']=='primary_tight')['metrics']['192']
    JB=(fine['rms_ppm']/100)**2
    comparison={}
    for mat,prefix in [('sensors2024','primary'),('ma2015','sensitivity')]:
        lo=next(j for j in jobs if j['name']==prefix+'_medium');hi=next(j for j in jobs if j['name']==prefix+'_fine')
        da=np.load(ROOT/'results'/lo['tag']/'field_192.npz');db=np.load(ROOT/'results'/hi['tag']/'field_192.npz')
        for key in ['r_mm','z_mm','weight_mm3']:np.testing.assert_array_equal(da[key],db[key])
        w=db['weight_mm3']/db['weight_mm3'].sum()
        comparison[mat]={'RMS_change_ppm':hi['result']['metrics']['192']['rms_ppm']-lo['result']['metrics']['192']['rms_ppm'],
                         'weighted_field_difference_RMS':{key:float(np.sqrt(w@(db[key]-da[key])**2)) for key in ['Br_T','Bz_T','Bmag_T','residual_ppm']}}
    passed=all(abs(v['RMS_change_ppm'])<.01 and v['weighted_field_difference_RMS']['residual_ppm']<.02 for v in comparison.values()) and abs(tight['rms_ppm']-medium['rms_ppm'])<.001
    if not passed:raise RuntimeError('Numerical convergence gate failed; inspect before next phase')
    from common_precision import evaluate_phase
    common=evaluate_phase(phase,p)
    common_checks={}
    for mat,prefix in [('sensors2024','primary'),('ma2015','sensitivity')]:
        independent=next(j for j in jobs if j['name']==prefix+'_fine')
        da=np.load(ROOT/'results'/independent['tag']/'field_192.npz')
        db=np.load(ROOT/'results'/f'common_phase{phase}_{mat}'/'field_192.npz')
        for key in ['r_mm','z_mm','weight_mm3']:np.testing.assert_array_equal(da[key],db[key])
        w=db['weight_mm3']/db['weight_mm3'].sum()
        common_checks[mat]={'rms_change_ppm':common[mat]['metrics']['192']['rms_ppm']-independent['result']['metrics']['192']['rms_ppm'],
                           'residual_distribution_RMS_difference_ppm':float(np.sqrt(w@(db['residual_ppm']-da['residual_ppm'])**2))}
        if abs(common_checks[mat]['rms_change_ppm'])>=.02 or common_checks[mat]['residual_distribution_RMS_difference_ppm']>=.05:
            raise RuntimeError('Common precision versus independent remesh gate failed')
    independent_fine=fine;fine=common['sensors2024']['metrics']['192'];JB=(fine['rms_ppm']/100)**2
    initial_met=opt['calls'][0]
    out={'phase':phase,'fixed_lambda':lam,'initial_source':origin,'initial_p_mm':initial.tolist(),'initial_metrics':initial_met,'selected_p_mm':p.tolist(),
         'selection':'lowest total objective among successfully solved feasible candidates in this run','optimizer_success':opt['optimizer_success'],'stop_reason':opt['message'],
         'callback_iterations':len(opt['history']),'objective_evaluations':len(opt['calls']),'RMS_threshold_stop':False,'optimization_settings':opt['settings'],
         'shape':stats,'fine_primary':fine,'fine_primary_J_B':JB,'J_t':stats['J_t'],'J_regularization':lam*stats['J_t'],'fine_primary_J_total':JB+lam*stats['J_t'],
         'optimizer_selected_metrics':best['metrics'],'stationarity':station,'numerical_convergence':comparison,'validation_passed':passed,
         'independent_fine_primary':independent_fine,'common_precision_checks':common_checks,'common_precision':common,
         'timing_s':{'optimization_including_setup':opt['wall_s'],'model_setup':opt['setup_s'],'first_forward':opt['calls'][0]['solve_s'],
                     'subsequent_forward_median':float(np.median([c['solve_s'] for c in opt['calls'][1:]])),'validation':time.perf_counter()-validation_start,'phase_wall':time.perf_counter()-start},
         'limitations':['Local constrained solution, not a global optimum','Identical h=.25/order4/L4.8/n192 reference mesh across every shape and material, cross-checked against independent physical remeshing','Material sensitivity is not a guaranteed uncertainty bound']}
    write_json(folder/'phase_summary.json',out)
    print('PHASE COMPLETE',json.dumps({k:out[k] for k in ['phase','fixed_lambda','shape','fine_primary','fine_primary_J_B','J_t','J_regularization','fine_primary_J_total','stop_reason','callback_iterations','timing_s']},indent=2),flush=True)

if __name__=='__main__':
    if sys.argv[1]=='validate':validate()
    elif sys.argv[1] in ['10','30']:execute(sys.argv[1])
    else:raise ValueError('Use validate, 10, or 30')
