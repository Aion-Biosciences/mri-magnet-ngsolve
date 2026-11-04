"""Plot the full measured GPU trace; no numerical solve."""
import csv,json,statistics
from pathlib import Path
from datetime import datetime
import numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1';O=R/'output'
read=lambda p:json.loads(p.read_text())
lines=lambda p:[json.loads(s) for s in p.read_text().splitlines() if s.strip()]
epoch=lambda s:datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
rows=lines(R/'logs/gpu_full_period.jsonl');coverage=read(R/'logs/gpu_coverage.json')
assert [q['sequence'] for q in rows]==list(range(len(rows)))
stages=read(R/'study_timing.json');opt=next(q for q in stages if q['stage']=='optimization')
start,end=epoch(opt['started_utc']),epoch(opt['finished_utc']);t0=epoch(rows[0]['utc'])
def stats(data):
 return dict(samples=len(data),mean_util_percent=statistics.mean(q['util_gpu_percent'] for q in data),median_util_percent=statistics.median(q['util_gpu_percent'] for q in data),max_util_percent=max(q['util_gpu_percent'] for q in data),peak_memory_MiB=max(q['memory_used_MiB'] for q in data),nonzero_fraction=sum(q['util_gpu_percent']>0 for q in data)/len(data))
selected=[q for q in rows if start<=epoch(q['utc'])<=end]
events=lines(R/'logs/worker_events.jsonl');ends=[q for q in events if q['event']=='end'];begins=[q for q in events if q['event']=='begin']
assert len(begins)==len(ends)
workers=[]
for q in ends:
 category='Adjoint' if q['mode']!='field' else ('Boundary FD' if 'boundary_fd' in q['folder'] else 'Forward')
 workers.append(dict(category=category,wall_s=q['wall_s'],start=epoch(q['utc']),end=epoch(q['finished_utc']),successful=q['successful']))
worker_times={k:dict(count=len(v),total_s=sum(v),median_s=statistics.median(v),min_s=min(v),max_s=max(v)) for k in ('Forward','Boundary FD','Adjoint') if (v:=[q['wall_s'] for q in workers if q['category']==k])}
with (O/'gpu_usage_full_period.csv').open('w',newline='') as f:
 fields=['utc','sequence','elapsed_s','util_gpu_percent','util_memory_percent','memory_used_MiB','power_W','temperature_C','pipeline_stage','optimizer_stage'];w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
 for q in rows:w.writerow(dict(q,pipeline_stage=q['pipeline'].get('stage')))
t=np.array([(epoch(q['utc'])-t0)/60 for q in rows]);u=np.array([q['util_gpu_percent'] for q in rows]);mem=np.array([q['memory_used_MiB']/1024 for q in rows])
gaps=np.where(np.diff(t)>2.5/60)[0]+1
fig,axes=plt.subplots(3,1,figsize=(14,8),sharex=True,gridspec_kw={'height_ratios':[3,2,1.1]},layout='constrained')
for ids in np.split(np.arange(len(rows)),gaps):
 axes[0].plot(t[ids],u[ids],color='#91acd0',lw=.6)
 smooth=np.array([u[max(ids[0],i-14):min(ids[-1]+1,i+16)].mean() for i in ids]);axes[0].plot(t[ids],smooth,color='#153e73',lw=1.4)
 axes[1].plot(t[ids],mem[ids],color='#177d72',lw=1)
colors={'Forward':'#e59e36','Boundary FD':'#9670bc','Adjoint':'#4e83c4'}
for q in workers:axes[2].broken_barh([((q['start']-t0)/60,(q['end']-q['start'])/60)],(.1,.65),color=colors[q['category']])
for ax in axes:
 ax.axvline((start-t0)/60,color='black',ls=':',lw=1);ax.axvline((end-t0)/60,color='black',ls=':',lw=1);ax.grid(alpha=.2)
for i,k in enumerate(colors):axes[2].plot([],[],color=colors[k],lw=8,label=k)
axes[2].legend(loc='upper left',ncol=3,fontsize=9);axes[2].set(ylim=(0,1),yticks=[],xlabel='Elapsed minutes from initial-field pipeline start')
axes[0].set(ylabel='GPU utilization [%]',ylim=(-2,102));axes[1].set(ylabel='GPU memory [GiB]')
fig.suptitle('H100 | 15 mm yoke, ROI z38 mm | measured 1 s samples\nDark line: 30-sample mean; dotted vertical lines: optimization start/end. Preflight and verification included.')
fig.savefig(O/'gpu_usage_timeline.png',dpi=170);plt.close(fig)
out=dict(coverage=coverage,all_stages=stats(rows),optimization=stats(selected),worker_times=worker_times,sampling_note='Discrete device utilization samples; not exact kernel occupancy or GPU compute wall time.',stage_timings=stages)
(O/'gpu_usage_analysis.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))
