"""Aggregate actual callback, worker and phase timings after independent checks."""
import csv,json,statistics
from datetime import datetime,timezone,timedelta
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v1';O=R/'output';A=P/'artifacts/lambda104_z38_xy15_h100_20261104'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
lines=lambda p:[json.loads(s) for s in p.read_text(encoding='utf8').splitlines() if s.strip()] if p.exists() else []
assert read(R/'independent_checks/results.json')['accepted']
rows=lines(R/'logs/iterations.jsonl');launch=lines(R/'logs/worker_stages.jsonl');gpu=lines(R/'logs/gpu_samples.jsonl')
stages=read(R/'study_timing.json');opt=next(v for v in stages if v['stage']=='optimization')
def dist(v):return dict(count=len(v),median_s=statistics.median(v),minimum_s=min(v),maximum_s=max(v),sum_s=sum(v)) if v else dict(count=0)
optresult=read(R/'results/optimization_result.json')
stats=dict(major_iterations=max([q['iteration'] for q in lines(R/'progress.jsonl') if q.get('stage') in ('optimizer_iteration','rejected_infeasible_geometry_iterate')],default=0),recorded_feasible_callbacks=len(rows),first_callback_s=rows[0]['iteration_wall_s'] if rows else None,
 steady_after_first=dist([v['iteration_wall_s'] for v in rows[1:]]),last_five=dist([v['iteration_wall_s'] for v in rows[-5:]]),
 terminal_sensitivity_and_shutdown_s=(datetime.fromisoformat(opt['finished_utc'])-datetime.fromisoformat(rows[-1]['utc'])).total_seconds() if rows else None,
 actual_field_launches=sum(v['mode']=='field' for v in launch),actual_gradient_worker_launches=sum(v['mode']!='field' for v in launch),
 boundary_FD_field_launches=sum(v['mode']=='field' and 'boundary_fd' in v['folder'] for v in launch),failed_worker_launches=sum(not v['successful'] for v in launch),
 sampled_GPU_max_MiB=max([v['used_MiB'] for v in gpu if 'used_MiB' in v],default=None),sampled_GPU_max_utilization_percent=max([v['util_percent'] for v in gpu if 'util_percent' in v],default=None),
 first_callback_excluded_from_steady_estimate=True,terminal_included_in_optimization_wall_time=True,
 note='Callback iterations, candidate field evaluations and gradient worker launches are distinct. Feasible-callback timing can span rejected callbacks, which are separately retained in all_major_iterations.csv. First gradient may reuse preflight; final gradient can occur after the final callback. GPU samples each10s are not continuous peaks.')
events=[q for q in lines(R/'progress.jsonl') if q['stage'] in ('optimizer_iteration','rejected_infeasible_geometry_iterate') and q['utc']>=opt['started_utc']]
by_iteration={q['iteration']:q for q in rows};last=0.;all_callbacks=[]
for event in events:
 q=dict(by_iteration.get(event['iteration'],{}))
 q.update(iteration=event['iteration'],utc=event['utc'],status=event['stage'],feasible_geometry=event['stage']=='optimizer_iteration',major_elapsed_s=event['elapsed_s'],major_interval_s=event['elapsed_s']-last)
 last=event['elapsed_s'];all_callbacks.append(q)
stats['rejected_geometry_callbacks']=sum(not q['feasible_geometry'] for q in all_callbacks)
util_samples=[float(v['util_percent']) for v in gpu if 'util_percent' in v]
stats['sampled_GPU_utilization']=dict(count=len(util_samples),mean_percent=statistics.mean(util_samples) if util_samples else None,median_percent=statistics.median(util_samples) if util_samples else None,nonzero_sample_fraction=sum(v>0 for v in util_samples)/len(util_samples) if util_samples else None,scope='Optimization telemetry sampled each10s; sample statistics, not continuous GPU kernel occupancy or exact active time.')
stats['all_major_callback_intervals_after_first']=dist([q['major_interval_s'] for q in all_callbacks[1:]])
stats['successful_worker_wall_time']=dict(
 field=dist([q['wall_s'] for q in launch if q['successful'] and q['mode']=='field']),
 gradient=dist([q['wall_s'] for q in launch if q['successful'] and q['mode']!='field']),
 boundary_FD_field=dist([q['wall_s'] for q in launch if q['successful'] and q['mode']=='field' and 'boundary_fd' in q['folder']]),
 non_boundary_field=dist([q['wall_s'] for q in launch if q['successful'] and q['mode']=='field' and 'boundary_fd' not in q['folder']]))
with (O/'all_major_iterations.csv').open('w',encoding='utf8',newline='') as f:
 keys=['iteration','utc','status','feasible_geometry','major_elapsed_s','major_interval_s','J','raw_RMS_ppm','detrended_RMS_ppm','mean_mT','gradient_norm_T_m','minimum_gap_mm','best_J']
 w=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore');w.writeheader();w.writerows(all_callbacks)
accuracy=read(R/'validation/gpu_preflight.json')
stats['paired_initial_forward']=dict(fast_solver_wall_s=accuracy['fast_solver_wall_s'],stock_solver_wall_s=accuracy['stock_solver_wall_s'],ratio_stock_over_fast=accuracy['stock_solver_wall_s']/accuracy['fast_solver_wall_s'],scope='One matched initial field: both use GPU linear solves. Fast assembly/reuse versus stock CPU assembly. Excludes mesh and adjoint; not all-CPU or whole-optimization speedup.')
(O/'performance_summary.json').write_text(json.dumps(stats,indent=2)+'\n')
fig,axs=plt.subplots(2,1,figsize=(10,7),layout='constrained',sharex=True);x=[r['iteration'] for r in rows]
axs[0].bar(x,[r['iteration_wall_s'] for r in rows],color='#cb8244');axs[0].set(ylabel='Callback interval [s]',title='Major iteration timing; terminal work reported separately')
for mode in ('field','gradient'):
 count=lambda r:sum(v['mode']==mode and v['successful'] and datetime.fromisoformat(v['utc'])+timedelta(seconds=v['wall_s'])<=datetime.fromisoformat(r['utc']) for v in launch)
 axs[1].plot(x,[count(r) for r in rows],'o-',label='Completed '+mode+' workers')
axs[1].set(xlabel='Major optimization iteration',ylabel='Cumulative workers');axs[1].legend()
for ax in axs:ax.grid(axis='y',alpha=.2)
fig.suptitle('Depth104 / ROI38 | H100 FP64 | measured logs');fig.savefig(O/'iteration_timing.png',dpi=170);plt.close(fig)
now=datetime.now(timezone.utc);login=datetime.fromisoformat(read(A/'connection_result.json')['utc'])
allstages=read(R/'validation/preflight_timing.json')+stages
build=R/'validation/build_preflight_timing.json'
if build.exists():allstages=read(build)+allstages
install=R/'reproduction/environment/installation.jsonl'
if install.exists():allstages=[dict(q,stage='environment_'+q['stage']) for q in lines(install) if 'wall_s' in q]+allstages
allstages += [dict(stage='local_'+q['stage'],wall_s=q['wall_s']) for q in lines(O/'local_artifact_timing.jsonl')]
recovery=read(A/'retrieval_receipt.json')
if 'wall_s' in recovery:allstages.append(dict(stage='Deer_full_recovery',wall_s=recovery['wall_s'],started_utc=recovery['started_utc'],finished_utc=recovery['verified_utc'],transfer_wall_s=recovery['transfer_wall_s'],archive_verification_wall_s=recovery['archive_verification_wall_s'],extraction_and_file_verification_wall_s=recovery['extraction_and_file_verification_wall_s']))
package=A/'completed_results_roi38_h100_v1.json'
if package.exists():allstages.append(dict(stage='remote_recovery_packaging',wall_s=read(package)['wall_s']))
timing=dict(asof_utc=now.isoformat(),verified_login_utc=login.isoformat(),overall_wall_s_from_login=(now-login).total_seconds(),optimization_wall_s=opt['wall_s'],stages=allstages,
 overall_scope='Elapsed UTC from verified SSH login, including environment preparation, data-transfer approval wait, build, verification, optimization, retrieval and local artifacts. Pre-login local setup is separately preserved in preparation records. Not GPU kernel time.',unassigned_intervals='Communication, approval and transfer waits included in total, not fabricated as solver phases.')
(O/'timing_summary.json').write_text(json.dumps(timing,indent=2)+'\n')
keys=['J','mean_mT','total_RMS_ppm','residual_RMS_ppm','gradient_norm_T_m','minimum_gap_mm']
with (O/'initial_final_comparison.csv').open('w',encoding='utf8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['stage',*keys]);w.writeheader()
 for label,data in [('initial_ROI38',read(R/'baseline/fit_result.json')),('final_independent_ROI38_p4',read(R/'results/endpoint_cold/endpoint.json'))]:w.writerow(dict(stage=label,**{k:data.get(k) for k in keys}))
print(json.dumps(stats))
