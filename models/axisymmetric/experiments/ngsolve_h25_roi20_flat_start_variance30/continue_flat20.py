"""Continue only an iteration-limited D20 run; preserve both stages exactly."""
from pathlib import Path
from datetime import datetime,timezone
import copy,hashlib,json,shutil,time
import numpy as np
import axisym as a
from run_flat20 import load,make_case
from run_regularized import weights,make_model,shape_metrics,projected
from shape_adjoint import face_map
from optimize_small import run
from optimization_run import write_json
ROOT=a.BASE
def main():
    start=time.perf_counter();aggregate=ROOT/'study/optimization';archive=ROOT/'study/optimization_stage1';stage2=ROOT/'study/optimization_stage2'
    if archive.exists() or stage2.exists():raise FileExistsError('Continuation already started; inspect saved stage before any retry')
    first=load(aggregate/'result.json');old_summary=load(ROOT/'study/optimization_summary.json')
    assert not first['optimizer_success'] and first['message']=='Iteration limit reached'
    assert old_summary['fixed_lambda']==weights()['30']==0.003692780068052225
    first_start_utc=(aggregate/'result.json').stat().st_mtime-first['wall_s']
    shutil.copytree(aggregate,archive);shutil.copyfile(ROOT/'study/optimization_summary.json',ROOT/'study/optimization_stage1_summary.json')
    shutil.copytree(ROOT/'inputs/optimized_flat_start',ROOT/'inputs/optimized_stage1_flat_start')
    original_hashes={str(p.relative_to(archive)):hashlib.sha256(p.read_bytes()).hexdigest() for p in archive.rglob('*') if p.is_file()}
    best1=load(archive/'best_feasible.json');lam=weights()['30']
    write_json(ROOT/'study/continuation_plan.json',{'reason':'First SLSQP stage reached maxiter=120 before ftol=1e-9. Continue from its lowest-total feasible shape.',
        'physical_conditions_changed':False,'lambda_changed':False,'maxiter_per_stage':120,'additional_stages':1,'first_stage_start_utc':datetime.fromtimestamp(first_start_utc,timezone.utc).isoformat(),
        'continuation_start_utc':datetime.now(timezone.utc).isoformat(),'original_stage_hashes':original_hashes})
    second=run('adjoint',maxiter=120,initial_p=np.array(best1['p_mm']),output_dir=stage2,model_factory=lambda:make_model(lam),trust_box=(-4.5,4.5),
        validation_path=ROOT/'verification/combined_gradient_validation.json',radius_mm=50,H_mm=25,initial_thickness_mm=8)
    best2=load(stage2/'best_feasible.json');selected_stage=stage2 if best2['metrics']['J']<best1['metrics']['J'] else archive
    best=load(selected_stage/'best_feasible.json');p=np.array(best['p_mm']);merged=copy.deepcopy(second)
    for key in ['calls','history']:
        new=copy.deepcopy(second[key])
        for row in new:row['elapsed_s']+=first['wall_s'];row['stage']=2
        old=copy.deepcopy(first[key])
        for row in old:row['stage']=1
        merged[key]=old+new
    merged['gradient_calls']=first['gradient_calls']+second['gradient_calls']
    merged['wall_s']=first['wall_s']+second['wall_s'];merged['setup_s']=first['setup_s']+second['setup_s'];merged['settings']=copy.deepcopy(first['settings'])
    merged['settings'].update(maxiter_per_stage=120,maxiter_total_budget=240,continuation_reason='Initial 120-iteration cap reached',RMS_threshold_stop=False)
    merged['stages']=[{'stage':i,'directory':str(folder),'iterations':len(v['history']),'success':v['optimizer_success'],'stop_reason':v['message'],'wall_s':v['wall_s']} for i,folder,v in [(1,archive,first),(2,stage2,second)]]
    merged['run_directory']=str(aggregate);merged['final']=best['metrics'];merged['p_mm']=p.tolist()
    write_json(aggregate/'result.json',merged);write_json(aggregate/'progress.json',{k:merged[k] for k in ['history','calls','gradient_calls']})
    for target in ['best_feasible','best_valid']:
        shutil.copyfile(selected_stage/'best_feasible.json',aggregate/(target+'.json'));shutil.copyfile(selected_stage/'best_feasible_profile.csv',aggregate/(target+'_profile.csv'))
    for name in ['last_valid.json','last_valid_profile.csv']:shutil.copyfile(stage2/name,aggregate/name)
    with (aggregate/'valid_evaluations.jsonl').open('w',encoding='utf-8') as dest:
        for i,folder in [(1,archive),(2,stage2)]:
            for line in (folder/'valid_evaluations.jsonl').read_text(encoding='utf-8').splitlines():
                row=json.loads(line);row['stage']=i;dest.write(json.dumps(row)+'\n')
    write_json(aggregate/'status.json',{'status':'COMPLETED' if second['optimizer_success'] else 'FAILED_OPTIMIZER','optimizer_success':second['optimizer_success'],'message':second['message'],'stages':merged['stages'],'original_stage_preserved':True})
    u,M=face_map();np.savetxt(ROOT/'inputs/optimized_flat_start/profile.csv',np.c_[50*u,M@p],delimiter=',',header='r_mm,front_z_mm',comments='',fmt='%.17g')
    write_json(ROOT/'inputs/optimized_flat_start/coefficients.json',{'p_mm':p})
    m=make_model(lam);met=m.solve(p,zero=True);gr,tm=m.adjoints()
    station={'p_mm':p,'metrics':met,'gradient':gr,'timing':tm,'projected_gradient_inf_per_mm':float(abs(projected(gr['J'],p)).max()),'active_bound_count':int(np.sum(abs(p)>4.5-1e-9))}
    write_json(aggregate/'stationarity.json',station)
    out={**old_summary,'selected_p_mm':p,'optimizer_success':second['optimizer_success'],'stop_reason':second['message'],'callback_iterations':len(merged['history']),
        'selected_metrics_D20':best['metrics'],'shape':shape_metrics(p),'stationarity':station,'optimization_stages':merged['stages'],
        'timing_s':{'optimization_including_setup':merged['wall_s'],'model_setup':merged['setup_s'],'first_forward':first['calls'][0]['solve_s'],
         'subsequent_forward_median':float(np.median([c['solve_s'] for c in merged['calls'][1:]])),
         'gradient_validation':old_summary['timing_s']['gradient_validation'],'optimization_stage_wall':old_summary['timing_s']['optimization_stage_wall']+time.perf_counter()-start,
         'optimization_clock_elapsed_including_continuation_preparation':time.time()-first_start_utc}}
    write_json(ROOT/'study/optimization_summary.json',out)
    assert original_hashes=={str(q.relative_to(archive)):hashlib.sha256(q.read_bytes()).hexdigest() for q in archive.rglob('*') if q.is_file()}
    print('CONTINUATION COMPLETE',json.dumps({k:out[k] for k in ['optimizer_success','stop_reason','callback_iterations','selected_metrics_D20','shape','timing_s','optimization_stages']},indent=2),flush=True)
    if not second['optimizer_success']:raise RuntimeError('Continuation did not converge; both stages preserved')
if __name__=='__main__':main()
