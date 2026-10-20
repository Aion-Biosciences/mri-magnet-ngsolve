"""Fixed-lambda H20/D35 flat start; retain every bounded SLSQP stage."""
from pathlib import Path
from datetime import datetime,timezone
import copy,json,shutil,time
import numpy as np
import axisym as a
from shape_adjoint import face_map
from run_regularized import make_model,weights,shape_metrics,projected,validate
from optimize_small import run
from optimization_run import write_json,json_value
ROOT=a.BASE;CASE='D100_H20_T8_ROI35_flat'
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def make_case(label,p):
    dest=ROOT/'inputs'/label
    if dest.exists():np.testing.assert_array_equal(load(dest/'coefficients.json')['p_mm'],p);return
    dest.mkdir();source=ROOT/'inputs'/CASE
    for n in ['initial_model.fem']+[q.name for q in source.glob('femm_*.csv')]:shutil.copyfile(source/n,dest/n)
    ref=load(source/'reference.json');ref.update(name=label,provenance='Independent physical mesh; identical D35/T3/H20 evaluation points and weights.');write_json(dest/'reference.json',ref)
    u,M=face_map();np.savetxt(dest/'profile.csv',np.c_[50*u,M@p],delimiter=',',header='r_mm,front_z_mm',comments='',fmt='%.17g');write_json(dest/'coefficients.json',{'p_mm':p})
def main():
    start=time.perf_counter();c=load(ROOT/'study/conditions.json');lam=weights()['30'];initial=np.zeros(10)
    assert c['H_mm']==20 and c['ROI_D_mm']==35 and lam==c['fixed_lambda']==.003692780068052225
    assert not c['lambda_recalibrated'] and load(ROOT/'verification/conditions_visual_qa.json')['accepted']
    assert load(ROOT/'verification/initial_quadrature.json')['passed']
    np.testing.assert_array_equal(c['initial_p_mm'],initial);assert shape_metrics(initial)['J_t']==0
    if (ROOT/'study/stage1').exists():raise FileExistsError('This run already started; preserve stages and diagnose before resuming')
    write_json(ROOT/'study/execution_start.json',{'utc':datetime.now(timezone.utc).isoformat(),'initial_p_mm':initial})
    validate();stages=[];calls=[];history=[];active=0.;setup=0.;gradcalls=[];best=None
    for stage in range(1,5):
        folder=ROOT/'study'/f'stage{stage}'
        opt=run('adjoint',maxiter=120,initial_p=initial,output_dir=folder,model_factory=lambda:make_model(lam),trust_box=(-4.5,4.5),validation_path=ROOT/'verification/combined_gradient_validation.json',radius_mm=50,H_mm=20,initial_thickness_mm=8)
        candidate=load(folder/'best_feasible.json')
        if best is None or candidate['metrics']['J']<best['metrics']['J']:best=candidate;best_folder=folder
        for key,dest in [('calls',calls),('history',history)]:
            rows=copy.deepcopy(opt[key])
            for row in rows:row['elapsed_s']+=active;row['stage']=stage
            dest.extend(rows)
        active+=opt['wall_s'];setup+=opt['setup_s'];gradcalls+=opt['gradient_calls']
        stages.append({'stage':stage,'iterations':len(opt['history']),'success':opt['optimizer_success'],'stop_reason':opt['message'],'wall_s':opt['wall_s']})
        write_json(ROOT/'study/stage_progress.json',{'stages':stages,'best':best,'total_iterations':len(history),'active_s':active})
        if opt['optimizer_success']:break
        if opt['message']!='Iteration limit reached':raise RuntimeError('Non-iteration-limit failure; continuation forbidden')
        initial=np.array(best['p_mm']);print('CONTINUE SAME CONDITIONS',stage,lam,best['metrics']['J'],flush=True)
    aggregate=ROOT/'study/optimization';aggregate.mkdir();merged=copy.deepcopy(opt)
    merged.update(calls=calls,history=history,gradient_calls=gradcalls,wall_s=active,setup_s=setup,p_mm=best['p_mm'],final=best['metrics'],stages=stages)
    merged['settings'].update(initial_p_mm=[0.]*10,H_mm=20,ROI_D_mm=35,ROI_T_mm=3,fixed_lambda=lam,lambda_recalibrated=False,ftol=1e-9,RMS_threshold_stop=False,maxiter_per_stage=120,initial_source='Exactly flat',optimization_quadrature_n=load(ROOT/'study/numerical_settings.json')['optimization_n'])
    write_json(aggregate/'result.json',merged)
    for n in ['best_feasible.json','best_feasible_profile.csv']:shutil.copyfile(best_folder/n,aggregate/n)
    p=np.array(best['p_mm']);make_case('flat_initial',np.zeros(10));make_case('optimized',p)
    model=make_model(lam);met=model.solve(p,zero=True);gr,tm=model.adjoints()
    station={'p_mm':p,'metrics':met,'gradient':gr,'timing':tm,'projected_gradient_inf_per_mm':float(abs(projected(gr['J'],p)).max()),'active_bound_count':int(np.sum(abs(p)>4.5-1e-9))};write_json(aggregate/'stationarity.json',station)
    out={'fixed_lambda':lam,'initial_p_mm':[0.]*10,'selected_p_mm':p,'optimizer_success':opt['optimizer_success'],'stop_reason':opt['message'],'callback_iterations':len(history),'optimization_stages':stages,'initial_metrics':calls[0],'selected_metrics':best['metrics'],'shape':shape_metrics(p),'stationarity':station,
         'timing_s':{'optimization_including_setup':active,'model_setup':setup,'first_forward':calls[0]['solve_s'],'subsequent_forward_median':float(np.median([v['solve_s'] for v in calls[1:]])),'gradient_validation':load(ROOT/'verification/combined_gradient_validation.json')['wall_s'],'optimization_stage_wall':time.perf_counter()-start}}
    write_json(ROOT/'study/optimization_summary.json',out);print('OPTIMIZATION COMPLETE',json.dumps(json_value(out)),flush=True)
    if not opt['optimizer_success']:raise RuntimeError('Four iteration-limited stages retained; convergence not established')
if __name__=='__main__':main()
