"""Measured recovery timings and comparison; reads completed logs only."""
import csv,json,statistics
from datetime import datetime,timezone,timedelta
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v2';O=R/'output';OLD=R.with_name(R.name.replace('_v2','_v1'))
read=lambda p:json.loads(p.read_text(encoding='utf8'))
lines=lambda p:[json.loads(s) for s in p.read_text(encoding='utf8').splitlines() if s.strip()]
assert read(R/'independent_checks/results.json')['accepted']
rows=lines(R/'logs/iterations.jsonl');launch=lines(R/'logs/worker_stages.jsonl');gpu=lines(R/'logs/gpu_samples.jsonl');timing=read(R/'recovery_timing.json')
selected=read(R/'results/selected_candidate.json');fast=read(R/'evaluations'/Path(selected['source_folder']).name/'results/field/result.json');stock=read(R/'results/endpoint_cold/result.json');cold=read(R/'results/endpoint_cold/endpoint.json')
matched=fast['DOF']==stock['DOF'] and fast['order']==stock['order'] and cold['same_mesh_as_selected']
opt=next(v for v in timing if v['stage']=='optimize')
terminal=(datetime.fromisoformat(opt['end_utc'])-datetime.fromisoformat(rows[-1]['utc'])).total_seconds()
def dist(v):
 return dict(count=len(v),median_s=statistics.median(v),minimum_s=min(v),maximum_s=max(v),sum_s=sum(v)) if v else dict(count=0)
stats=dict(prior_major_iterations=12,restart_major_iterations=len(rows),overall_major_iterations=12+len(rows),first_cached_iteration_s=rows[0]['iteration_wall_s'],steady_after_first=dist([v['iteration_wall_s'] for v in rows[1:]]),last_five=dist([v['iteration_wall_s'] for v in rows[-5:]]),terminal_sensitivity_and_shutdown_s=terminal,terminal_included_in_optimize_wall_time=True,
 actual_field_launches=sum(v['mode']=='field' for v in launch),actual_gradient_launches=sum(v['mode']!='field' for v in launch),boundary_FD_field_launches=sum(v['mode']=='field' and 'boundary_fd' in v['folder'] for v in launch),failed_field_launches=sum(v['mode']=='field' and not v['successful'] for v in launch),
 sampled_GPU_max_MiB=max(v['used_MiB'] for v in gpu if 'used_MiB' in v),sampled_GPU_max_utilization_percent=max(v['util_percent'] for v in gpu if 'util_percent' in v),
 paired_forward_timing=dict(same_saved_mesh=matched,fast_solver_wall_s=fast['total_wall_s'],stock_solver_wall_s=stock['total_wall_s'],ratio_stock_over_fast=stock['total_wall_s']/fast['total_wall_s'] if matched else None,fast_Newton_updates=fast['Newton_updates'],stock_Newton_updates=stock['Newton_updates'],scope='Single matched solve observation: both use GPU linear solves. Fast GPU assembly/reuse versus independent stock CPU assembly, zero start. Excludes mesh/process/adjoint, and is NOT all-CPU or whole optimization speedup.'),
 stages=timing,definitions=['First iteration reuses preflight gradient; excluded from steady timing.','Major callback intervals include line search and boundary finite-difference solves. Terminal sensitivity after the final callback is included in optimizer total.','10-second GPU samples are not continuous peaks.','Wall times include waits/overhead; they are not GPU kernel time.'])
(O/'performance_summary.json').write_text(json.dumps(stats,indent=2)+'\n',encoding='utf8')
fig,axs=plt.subplots(2,1,figsize=(10,7),layout='constrained',sharex=True)
x=[12+r['iteration'] for r in rows]
axs[0].bar(x,[r['iteration_wall_s'] for r in rows],color=['#629db5']+['#cb8244']*(len(rows)-1));axs[0].set(ylabel='Callback interval [s]',title='Restart iteration timing (final sensitivity is reported separately)')
def count(r,mode):
 return sum(v['mode']==mode and v['successful'] and datetime.fromisoformat(v['utc'])+timedelta(seconds=v['wall_s'])<=datetime.fromisoformat(r['utc']) for v in launch)
for mode in ('field','gradient'):axs[1].plot(x,[count(r,mode) for r in rows],'o-',label='Completed '+mode+' workers')
axs[1].set(xlabel='Overall major iteration (prior 12 + restart)',ylabel='Cumulative workers in restart');axs[1].legend()
for ax in axs:ax.grid(axis='y',alpha=.2)
fig.suptitle('Depth104 / ROI40 | A100 FP64 | measured recovery logs');fig.savefig(O/'iteration_timing.png',dpi=170);plt.close(fig)
keys=['J','mean_mT','total_RMS_ppm','residual_RMS_ppm','gradient_norm_T_m','minimum_gap_mm']
with (O/'original_restart_final_comparison.csv').open('w',encoding='utf8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['stage',*keys]);w.writeheader()
 for label,data in [('original_initial',read(OLD/'initial_evaluation/fit_result.json')),('restart_initial',read(R/'baseline/fit_result.json')),('final_independent_p4',cold)]:w.writerow({'stage':label,**{k:data.get(k) for k in keys}})
print(json.dumps(stats,indent=2))
