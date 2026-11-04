"""Analyze raw one-second telemetry, preserve gaps, and render a reproducible timeline."""
import csv,hashlib,json,statistics
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
P=Path(__file__).resolve().parents[1]
N='opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v3';R=P/'runs'/N;O=R/'output'
FAILED=P/'runs/opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v2'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def lines(p):return [json.loads(s) for s in p.read_text().splitlines() if s.strip()] if p.exists() else []
def epoch(s):return datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
def save(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n',encoding='utf8')
assert read(R/'independent_checks/results.json')['accepted']
rows=[];audits=[]
for attempt,root in [('v2 setup failure (0 iterations)',FAILED),('v3 additional5',R)]:
 data=lines(root/'logs/gpu_full_period.jsonl');assert data,attempt
 gaps=[{'sequence_before':a['sequence'],'seconds':b['monotonic_s']-a['monotonic_s']} for a,b in zip(data,data[1:]) if b['monotonic_s']-a['monotonic_s']>2.5]
 utc_monotonic_error=max(abs((epoch(b['utc'])-epoch(a['utc']))-(b['monotonic_s']-a['monotonic_s'])) for a,b in zip(data,data[1:]))
 assert utc_monotonic_error<.1,'Wall clock discontinuity: inspect timestamps before plotting'
 audit=dict(attempt=attempt,samples=len(data),first_utc=data[0]['utc'],last_utc=data[-1]['utc'],sequence_contiguous=[r['sequence'] for r in data]==list(range(len(data))),gaps_over_2_5s=gaps,max_interval_s=max(b['monotonic_s']-a['monotonic_s'] for a,b in zip(data,data[1:])),max_UTC_vs_monotonic_interval_error_s=utc_monotonic_error)
 if root==R:
  recorded=read(root/'logs/gpu_coverage.json');audit['recorded_coverage']=recorded
  assert recorded['passed'] and audit['sequence_contiguous'] and not gaps
 for row in data:row=dict(row,attempt=attempt,epoch=epoch(row['utc']));rows.append(row)
 audits.append(audit)
rows.sort(key=lambda r:r['epoch']);t0=rows[0]['epoch'];t1=rows[-1]['epoch']
stages=read(R/'study_timing.json');opt=next(q for q in stages if q['stage']=='optimization')
opt_start,opt_end=epoch(opt['started_utc']),epoch(opt['finished_utc'])
selected=[r for r in rows if r['attempt']=='v3 additional5' and opt_start<=r['epoch']<=opt_end]
def stats(data):
 return dict(samples=len(data),mean_util_percent=statistics.mean(r['util_gpu_percent'] for r in data),median_util_percent=statistics.median(r['util_gpu_percent'] for r in data),max_util_percent=max(r['util_gpu_percent'] for r in data),nonzero_fraction=sum(r['util_gpu_percent']>0 for r in data)/len(data),peak_memory_MiB=max(r['memory_used_MiB'] for r in data),mean_power_W=statistics.mean(r['power_W'] for r in data))
with (O/'gpu_usage_full_period.csv').open('w',newline='',encoding='utf8') as f:
 fields=['utc','attempt','sequence','elapsed_s','gpu_timestamp','util_gpu_percent','util_memory_percent','memory_used_MiB','power_W','temperature_C','clock_sm_MHz','pstate','pipeline_stage','optimizer_stage']
 w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
 for r in rows:w.writerow(dict(r,pipeline_stage=r.get('pipeline',{}).get('stage')))
events=lines(R/'logs/worker_events.jsonl');ends=[r for r in events if r['event']=='end'];begins=[r for r in events if r['event']=='begin']
assert len(ends)==len(begins),'Missing worker end record'
worker_bands=[]
for e in ends:
 label='Adjoint' if e['mode']!='field' else ('Boundary FD' if 'boundary_fd' in e['folder'] else 'Forward')
 worker_bands.append(dict(label=label,start=epoch(e['utc']),end=epoch(e['finished_utc']),wall_s=e['wall_s'],folder=e['folder'],successful=e['successful']))
checkbands=[]
for name in ('cold','p5','outer'):
 progress=lines(R/'results'/('endpoint_'+name)/'progress.jsonl')
 if progress:checkbands.append(dict(label='Check '+name,start=epoch(progress[0]['utc']),end=epoch(progress[-1]['utc'])))
colors={'Forward':'#e59e36','Boundary FD':'#9670bc','Adjoint':'#4e83c4','Check cold':'#31a77d','Check p5':'#268f9b','Check outer':'#b56e51'}
fig,axes=plt.subplots(3,1,figsize=(14,8.8),sharex=True,gridspec_kw={'height_ratios':[3,2,1.1]})
fig.subplots_adjust(left=.075,right=.985,top=.875,bottom=.20,hspace=.12)
for attempt in ['v2 setup failure (0 iterations)','v3 additional5']:
 data=[r for r in rows if r['attempt']==attempt];x=np.array([(r['epoch']-t0)/60 for r in data]);u=np.array([r['util_gpu_percent'] for r in data]);mem=np.array([r['memory_used_MiB']/1024 for r in data])
 # Each attempt is a separate line: no fabricated interpolation through the restart gap.
 axes[0].plot(x,u,lw=.65,color='#83acdc',alpha=.9,label='1 s samples' if attempt.startswith('v2') else None)
 smooth=np.array([np.mean(u[max(0,i-14):min(len(u),i+16)]) for i in range(len(u))])
 axes[0].plot(x,smooth,color='#163d70',lw=1.4,label='30-sample rolling mean' if attempt.startswith('v2') else None)
 axes[1].plot(x,mem,lw=1.1,color='#177d72')
gap_left=(epoch(audits[0]['last_utc'])-t0)/60;gap_right=(epoch(audits[1]['first_utc'])-t0)/60
for ax in axes:
 ax.axvspan(gap_left,gap_right,color='#dddddd',alpha=.65);ax.grid(alpha=.2)
 axes[2].set_ylim(0,1)
for b in worker_bands+checkbands:
 start=(b['start']-t0)/60;duration=(b['end']-b['start'])/60
 axes[2].broken_barh([(start,duration)],(.1,.65),facecolors=colors[b['label']],linewidth=0)
iterations=lines(R/'logs/iterations.jsonl')
for q in iterations:
 x=(epoch(q['utc'])-t0)/60
 axes[0].axvline(x,color='#555',lw=.65,ls=':');axes[0].text(x,106,str(q['iteration']),ha='center',fontsize=9)
axes[0].set(ylabel='GPU utilization [%]',ylim=(-2,112));axes[0].legend(loc='upper right',fontsize=9)
fig.text(.075,.892,'Dotted markers: completed additional iterations (limit 5). Grey band: stopped task / repair; not sampled.',fontsize=10)
axes[1].set(ylabel='GPU memory [GiB]',ylim=(0,max(r['memory_used_MiB']/1024 for r in rows)*1.12))
axes[2].set(yticks=[],ylabel='Work stage',xlabel='Elapsed minutes from '+datetime.fromtimestamp(t0,timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'),xlim=(0,(t1-t0)/60))
fig.legend(handles=[Patch(color=c,label=k) for k,c in colors.items()],ncol=6,loc='lower center',bbox_to_anchor=(.52,.075),fontsize=9)
result=read(R/'results/optimization_result.json');sample=stats(selected)
fig.suptitle(f"H100 | ROI 38 mm, ellipsoid 15 x 15 x 3 mm | {result['iterations']} additional iterations\nGPU utilization, memory and numerical stages (timestamped 1-second sampling)",fontsize=14,y=.98)
fig.text(.075,.025,f"Optimization samples: mean {sample['mean_util_percent']:.1f}%, max {sample['max_util_percent']:.0f}%; sampled memory peak {sample['peak_memory_MiB']/1024:.2f} GiB.\nDiscrete sampling is not continuous GPU occupancy. Full successful pipeline: no missing sequence numbers or sampling gaps above 2.5 s.",fontsize=9)
fig.savefig(O/'gpu_usage_timeline.png',dpi=190,bbox_inches='tight');plt.close(fig)
gap=dict(start_utc=audits[0]['last_utc'],end_utc=audits[1]['first_utc'],seconds=epoch(audits[1]['first_utc'])-epoch(audits[0]['last_utc']),reason='Task stopped after zero-iteration setup failure; corrected preparation. Not represented as measured GPU inactivity.')
report=dict(complete=True,attempts=audits,restart_interval_not_sampled=gap,optimization=stats(selected),full_successful_pipeline=stats([r for r in rows if r['attempt']=='v3 additional5']),
 worker_records=len(ends),worker_events_complete=True,worker_bands=worker_bands,independent_check_bands=checkbands,
 maximum_additional_iterations=5,actual_additional_iterations=result['iterations'],termination=result['termination'],
 no_missing_sample_sequences=True,no_gaps_over_2_5s_within_successful_pipeline=not audits[1]['gaps_over_2_5s'],
 sources={str(p.relative_to(P)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [R/'logs/gpu_full_period.jsonl',FAILED/'logs/gpu_full_period.jsonl',R/'logs/worker_events.jsonl',R/'study_timing.json']})
report['optimization_worker_breakdown']={}
for label in ('Forward','Boundary FD','Adjoint'):
 bands=[b for b in worker_bands if b['label']==label]
 samples=[r for r in selected if any(b['start']<=r['epoch']<=b['end'] for b in bands)]
 report['optimization_worker_breakdown'][label]=dict(count=len(bands),wall_s=sum(b['wall_s'] for b in bands),sampled_GPU=stats(samples) if samples else None)
report['iteration_times_s']=[q['iteration_wall_s'] for q in iterations]
report['steady_iteration_time_median_s']=statistics.median(report['iteration_times_s'][1:])
save(O/'gpu_usage_analysis.json',report);print(json.dumps({k:v for k,v in report.items() if k not in ('worker_bands','sources','independent_check_bands')}))
