"""Summarize measured logs after recovery; never execute a numerical worker."""
import json,statistics
from datetime import datetime,timezone,timedelta
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v1';O=R/'output';A=P/'artifacts/lambda104_readonly_20261103'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
lines=lambda p:[json.loads(s) for s in p.read_text(encoding='utf8').splitlines() if s.strip()]
rows=lines(R/'logs/iterations.jsonl');gpu=lines(R/'logs/gpu_samples.jsonl');launch=lines(R/'logs/worker_stages.jsonl');clock=read(R/'task_timing.json')
assert read(R/'independent_checks/results.json')['accepted'] and rows
selected=read(R/'results/selected_candidate.json');fast=read(R/'evaluations'/Path(selected['source_folder']).name/'results/field/result.json');stock=read(R/'results/endpoint_cold/result.json');cold=read(R/'results/endpoint_cold/endpoint.json')
matched=fast['DOF']==stock['DOF'] and fast['order']==stock['order'] and cold['same_mesh_as_selected']
paired=dict(fast_solver_internal_wall_s=fast['total_wall_s'],stock_solver_internal_wall_s=stock['total_wall_s'],ratio_stock_over_fast=stock['total_wall_s']/fast['total_wall_s'] if matched else None,same_saved_mesh=matched,DOF=fast['DOF'],order=fast['order'],fast_Newton_updates=fast['Newton_updates'],stock_Newton_updates=stock['Newton_updates'],scope='Single paired solve-phase observation on the selected geometry and mesh. Both use GPU linear solves. Fast GPU assembly/reuse versus independent stock CPU assembly without residual reuse; excludes mesh generation, process startup, output saves and adjoint. Not an all-CPU speedup or total-optimization benchmark.')
def distribution(v):
 return dict(count=len(v),median_s=statistics.median(v),minimum_s=min(v),maximum_s=max(v),sum_s=sum(v)) if v else dict(count=0)
stats=dict(major_iterations=len(rows),first_iteration_s=rows[0]['iteration_wall_s'],all_iterations=distribution([v['iteration_wall_s'] for v in rows]),
 without_boundary_FD_after_first=distribution([v['iteration_wall_s'] for v in rows[1:] if not v['boundary_field_evaluations']]),
 with_boundary_FD=distribution([v['iteration_wall_s'] for v in rows if v['boundary_field_evaluations']]),
 actual_field_launches=sum(v['mode']=='field' for v in launch),actual_gradient_launches=sum(v['mode']!='field' for v in launch),
 boundary_FD_field_launches=sum(v['mode']=='field' and 'boundary_fd' in v['folder'] for v in launch),
 failed_field_launches=sum(v['mode']=='field' and not v['successful'] for v in launch),
 successful_field_launches=sum(v['mode']=='field' and v['successful'] for v in launch),
 sampled_GPU_max_MiB=max(v['used_MiB'] for v in gpu if 'used_MiB' in v),sampled_GPU_max_utilization_percent=max(v['util_percent'] for v in gpu if 'util_percent' in v),
 paired_forward_timing=paired,
 definitions=['A major callback interval includes work since the previous callback, including line searches and gradient checks.',
 'GPU values are 10-second samples, not continuous peak measurements.',
 'No same-problem all-CPU benchmark was run; speedup ratio is not established by pathway verification.'])
(O/'performance_summary.json').write_text(json.dumps(stats,indent=2)+'\n')
fig,axs=plt.subplots(2,1,figsize=(10,7),layout='constrained',sharex=True)
colors=['#cc793c' if r['boundary_field_evaluations'] else '#386c99' for r in rows]
axs[0].bar([r['iteration'] for r in rows],[r['iteration_wall_s'] for r in rows],color=colors)
axs[0].set(ylabel='Wall time [s]',title='Major-iteration interval; orange includes boundary sensitivity fields')
def completed_count(r,mode):
 return sum(v['mode']==mode and v['successful'] and datetime.fromisoformat(v['utc'])+timedelta(seconds=v['wall_s'])<=datetime.fromisoformat(r['utc']) for v in launch)
axs[1].plot([r['iteration'] for r in rows],[completed_count(r,'field') for r in rows],'o-',label='Completed field workers (cumulative)')
axs[1].plot([r['iteration'] for r in rows],[completed_count(r,'gradient') for r in rows],'.-',label='Completed adjoint workers (cumulative)')
axs[1].set(xlabel='Major iteration',ylabel='Count');axs[1].legend();axs[0].grid(axis='y',alpha=.2);axs[1].grid(alpha=.2)
fig.suptitle('Depth104 / ROI40 | A100-SXM4-40GB | measured run timings')
fig.savefig(O/'iteration_timing.png',dpi=170);plt.close(fig)
stamp=datetime.now(timezone.utc);login=read(A/'connection_result.json')['utc']
builds=[]
for s in (A/'build_preflight_console.log').read_text(encoding='utf8').splitlines():
 if s.startswith('{'):
  q=json.loads(s)
  if 'wall_s' in q:builds.append(q)
local=lines(O/'local_artifact_timing.jsonl') if (O/'local_artifact_timing.jsonl').exists() else []
total=dict(as_of_utc=stamp.isoformat(),scope_start='successful authenticated connection',started_utc=login,
 wall_s_from_verified_login=(stamp-datetime.fromisoformat(login)).total_seconds(),
 numeric_pipeline=clock,compile_and_smoke_stages=builds,local_artifact_stages=local,performance=stats,
 included_scope='Verified SSH login, isolated installation (including failed log-encoding attempt and retry), setup, transfer, initial field, gradient validation, optimization, independent checks, postprocessing and recovery through as_of_utc.',
 excluded_scope='Earlier proposal drawing/approval and untimed work before the verified login. Later report rendering/QA is added when the timing summary is refreshed.',
 clocks='Phase durations use monotonic clocks on the executing host. Cross-host elapsed time uses UTC and includes pauses and human/tool overhead; it is not the sum of CPU/GPU execution time.')
(O/'timing_summary.json').write_text(json.dumps(total,indent=2)+'\n')
print(json.dumps(stats,indent=2))
