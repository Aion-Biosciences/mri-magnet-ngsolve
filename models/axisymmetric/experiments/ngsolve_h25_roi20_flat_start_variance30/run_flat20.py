"""D20 ROI: inherit fixed lambda and start from a perfectly flat 8 mm pole."""
from pathlib import Path
import json,time,shutil,sys
import numpy as np
import axisym as a
from shape_adjoint import face_map
from run_regularized import weights,make_model,shape_metrics,projected,validate
from optimize_small import run
from optimization_run import write_json

ROOT=a.BASE;CASE='D100_H25_T8_ROI20_flat'
def load(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def make_case(label,p):
    dest=ROOT/'inputs'/label
    if dest.exists():
        np.testing.assert_array_equal(load(dest/'coefficients.json')['p_mm'],p);return
    dest.mkdir();source=ROOT/'inputs'/CASE
    for name in ['initial_model.fem','femm_24.csv','femm_96.csv','femm_192.csv']:shutil.copyfile(source/name,dest/name)
    ref=load(source/'reference.json');ref.update(name=label,provenance='Independent physical remesh; fixed D20/T3/H25 ROI and unchanged N40/45# material definitions.');write_json(dest/'reference.json',ref)
    u,M=face_map();np.savetxt(dest/'profile.csv',np.c_[50*u,M@p],delimiter=',',header='r_mm,front_z_mm',comments='',fmt='%.17g')
    write_json(dest/'coefficients.json',{'p_mm':p})
def optimize():
    start=time.perf_counter();cond=load(ROOT/'study/conditions.json');lam=weights()['30']
    assert cond['ROI_D_mm']==20 and lam==cond['fixed_lambda'] and cond['lambda_recalibrated'] is False
    assert load(ROOT/'verification/conditions_visual_qa.json')['accepted']
    previous=load(ROOT/'baseline/previous_d20_summary.json');initial=np.zeros(10)
    np.testing.assert_array_equal(initial,cond['initial_p_mm']);assert lam==previous['fixed_lambda']
    assert np.array_equal(initial,np.zeros(10)) and shape_metrics(initial)['J_t']==0
    validate()
    opt=run('adjoint',maxiter=120,initial_p=initial,output_dir=ROOT/'study/optimization',model_factory=lambda:make_model(lam),
            trust_box=(-4.5,4.5),validation_path=ROOT/'verification/combined_gradient_validation.json',radius_mm=50,H_mm=25,initial_thickness_mm=8)
    best=load(ROOT/'study/optimization/best_feasible.json');p=np.array(best['p_mm'])
    opt['settings'].update(ROI_D_mm=20,ROI_T_mm=3,fixed_lambda=lam,lambda_recalibrated=False,ftol=1e-9,RMS_threshold_stop=False,objective='J_total=(RMS_ppm/100)^2+fixed_lambda*Var_dr(t)/(1mm)^2',initial_source='Perfectly flat, all shape coefficients zero')
    write_json(ROOT/'study/optimization/result.json',opt)
    make_case('flat_initial',initial);make_case('optimized_flat_start',p)
    m=make_model(lam);met=m.solve(p,zero=True);gr,tm=m.adjoints()
    station={'p_mm':p,'metrics':met,'gradient':gr,'timing':tm,'projected_gradient_inf_per_mm':float(abs(projected(gr['J'],p)).max()),'active_bound_count':int(np.sum(abs(p)>4.5-1e-9))}
    write_json(ROOT/'study/optimization/stationarity.json',station)
    out={'fixed_lambda':lam,'initial_p_mm':initial,'selected_p_mm':p,'optimizer_success':opt['optimizer_success'],'stop_reason':opt['message'],
         'callback_iterations':len(opt['history']),'initial_metrics_D20':opt['calls'][0],'selected_metrics_D20':best['metrics'],
         'shape':shape_metrics(p),'stationarity':station,'local_solution':True,
         'timing_s':{'optimization_including_setup':opt['wall_s'],'model_setup':opt['setup_s'],'first_forward':opt['calls'][0]['solve_s'],
                     'subsequent_forward_median':float(np.median([c['solve_s'] for c in opt['calls'][1:]])),
                     'gradient_validation':load(ROOT/'verification/combined_gradient_validation.json')['wall_s'],'optimization_stage_wall':time.perf_counter()-start}}
    write_json(ROOT/'study/optimization_summary.json',out)
    print('OPTIMIZATION COMPLETE',json.dumps({k:out[k] for k in ['optimizer_success','stop_reason','callback_iterations','initial_metrics_D20','selected_metrics_D20','shape','timing_s']},indent=2),flush=True)
    if not opt['optimizer_success']:raise RuntimeError('Optimizer did not converge; best feasible shape preserved for diagnosis')
if __name__=='__main__':
    if sys.argv[1]=='optimize':optimize()
    else:raise ValueError('Use optimize')
