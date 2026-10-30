"""Summarize completed benchmark evidence; never starts numerical work."""
from pathlib import Path
import json, csv, hashlib, zipfile, datetime, statistics

B=Path(__file__).resolve().parent
R=B/'returned'
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,v): p.write_text(json.dumps(v,indent=2,ensure_ascii=False),encoding='utf8')
old=read(B/'reference/m5_baseline_fit.json')
new=read(R/'run/baseline/fit_result.json')
old_progress=read(B/'reference/m5_first3_progress.json')
new_progress=[json.loads(s) for s in (R/'run/progress.jsonl').read_text().splitlines() if s]
oi=[r for r in old_progress if r['stage']=='optimizer_iteration'][:3]
ni=[r for r in new_progress if r['stage']=='optimizer_iteration']
assert len(oi)==len(ni)==3
result=read(R/'run/results/optimization_result.json')
assert result['iterations']==3 and 'BENCHMARK_LIMIT' in result['termination']['reason']
assert result['unique_FEM_evaluations']==33
assert read(R/'run/benchmark_optimize_timing.json')['returncode']==0
timings=[{'scope':'cold_baseline_Python_entry','old_m5_s':old['total_s'],'new_m8a_s':new['total_s']}]
for i,(a,b) in enumerate(zip(oi,ni),1):
    timings.append({'scope':f'optimizer_to_callback_{i}_excluding_baseline','old_m5_s':a['elapsed_s'],'new_m8a_s':b['elapsed_s']})
for row in timings:
    row['observed_speed_ratio']=row['old_m5_s']/row['new_m8a_s']
    row['elapsed_reduction_percent']=100*(1-row['new_m8a_s']/row['old_m5_s'])
stages=[]
for k,v in new['timing_s'].items():
    stages.append({'stage':k,'old_m5_s':old['timing_s'].get(k),'new_m8a_s':v,'share_new_baseline_percent':100*v/new['total_s']})
iterations=[]
for a,b in zip(oi,ni):
    iterations.append({'iteration':a['iteration'],'old_elapsed_s':a['elapsed_s'],'new_elapsed_s':b['elapsed_s'],'old_mean_mT':a['mean_mT'],'new_mean_mT':b['mean_mT'],'mean_difference_mT':b['mean_mT']-a['mean_mT'],'old_weighted_RMS_ppm':a['weighted_RMS_ppm'],'new_weighted_RMS_ppm':b['weighted_RMS_ppm'],'weighted_difference_ppm':b['weighted_RMS_ppm']-a['weighted_RMS_ppm'],'old_FEM_evaluations':a['FEM_evaluations'],'new_FEM_evaluations':b['FEM_evaluations']})
gradients={}
for name,rows in [('old_m5',old_progress),('new_m8a',new_progress)]:
    t=None;values=[]
    for row in rows:
        if row['stage']=='gradient_batch':t=row['elapsed_s']
        if row['stage']=='gradient_complete' and t is not None:values.append(row['elapsed_s']-t);t=None
    gradients[name]=values[:3]
evaluations=[read(p) for p in sorted((R/'run/evaluations').glob('*/fit_result.json'))]
assert len(evaluations)==33 and all(x['nonlinear_residual']<1e-12 for x in evaluations)
assert new['DOF']==old['DOF'] and abs(new['mean_mT']-old['mean_mT'])<1e-10
profile={k:sum(x['timing_s'].get(k,0) for x in evaluations) for k in new['timing_s']}
summary={'generated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'completed':True,'scope':'D05 original z40-adopted start, z35 ROI; three major SLSQP callbacks only, not convergence','timings':timings,'gradient_batch_elapsed_s':gradients,'iterations':iterations,'baseline':{'old_mean_mT':old['mean_mT'],'new_mean_mT':new['mean_mT'],'old_weighted_RMS_ppm':old['weighted_RMS_ppm'],'new_weighted_RMS_ppm':new['weighted_RMS_ppm'],'DOF':new['DOF'],'residual':new['nonlinear_residual'],'CG_old':old['CG_iterations'],'CG_new':new['CG_iterations'],'Newton_updates':new['Newton_updates']},'configuration':{'processes':6,'NGSolve_threads_each':16,'BLAS_threads_each':1,'BDDC_refresh':'Newton iteration even or preceding linear solve >160 CG steps','physics_accuracy_unchanged':True,'new_remeshed_FEM_solves_in_optimization':33,'cold_baselines':1,'gradient_method':'10-angle feasible one-sided remeshed independent cold FEM differences, 0.25 degrees'},'peak_RSS':{'cold_process_tree_bytes':read(R/'run/benchmark_baseline_timing.json')['peak_process_tree_RSS_bytes'],'optimization_process_tree_bytes':read(R/'run/benchmark_optimize_timing.json')['peak_process_tree_RSS_bytes'],'sampling_seconds':1,'caveat':'Sum of process RSS can double-count shared pages; not physical memory peak.'},'independent_job_times':{'sum_33_evaluation_Python_entry_s':sum(x['total_s'] for x in evaluations),'stage_sums':profile,'caveat':'Concurrent worker elapsed times summed; not critical-path wall or CPU core-seconds.'},'validation':{'all_34_fields_converged':True,'max_33_field_residual':max(x['nonlinear_residual'] for x in evaluations),'max_iteration_mean_difference_mT':max(abs(x['mean_difference_mT']) for x in iterations),'max_iteration_objective_difference_ppm':max(abs(x['weighted_difference_ppm']) for x in iterations),'termination':result['termination']},'limitations':['One run per platform; no repeated-trial uncertainty estimate.','Historical m5 run was not rerun simultaneously.','Same physical model, initial point, mesh controls, accuracy, concurrency and major-iteration count; remeshing and floating point may slightly change later trajectories.','m5 has 48 physical cores/96 SMT threads; m8a has 96 physical cores/96 threads. Comparison is whole-instance throughput, not equal-physical-core performance.','Python/NGSolve/NumPy/SciPy version numbers match historical evidence; OS, compiler/build and BLAS differ. Thus not an isolated CPU-only causal speedup.','m5 baseline excluded full plots; new baseline uses same scope. Python entry includes imports, mesh, cold nonlinear solve, basic ROI/axis and state output.','No full convergence, new fine-mesh validation or GPU benchmark was requested/performed.']}
save(B/'comparison_summary.json',summary)
for name,rows in [('timing_comparison.csv',timings),('baseline_stage_timing.csv',stages),('iteration_comparison.csv',iterations)]:
    with (B/name).open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
print(json.dumps(summary,ensure_ascii=False,indent=2))
