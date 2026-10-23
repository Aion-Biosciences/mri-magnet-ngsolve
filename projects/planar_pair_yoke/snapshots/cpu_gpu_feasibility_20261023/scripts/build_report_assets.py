"""Render measured CPU timings only; no field recomputation."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'): os.environ[key]='1'
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1]
d=json.loads((ROOT/'results/final_summary.json').read_text())
p={x['component']:x for x in d['production_components']}
out=ROOT/'figures';out.mkdir(exist_ok=True)
groups=[
('Residual / line search',['state_residual_and_backtracking'],'#43729c'),
('Tangent matrix assembly',['state_tangent_assembly','gradient_tangent_assembly'],'#2a9d8f'),
('12 residual parameter derivatives',['12_parameter_residual_derivatives'],'#e9b44c'),
('All factorization and linear solves',['state_factorization','gradient_factorization','state_correction_solves','objective_rhs_and_adjoint','12_field_tangent_predictor_solves'],'#bc6c6c'),
('ROI / geometry / other',['geometry_quality','ROI_metrics','other_inside_eval'],'#969aa0')]
fig,(ax,ax2)=plt.subplots(2,1,figsize=(11.8,7.8),gridspec_kw={'height_ratios':[1.35,1]})
labels=['1 thread, no TaskManager','8 threads + TaskManager']
left=np.zeros(2)
for name,keys,color in groups:
    vals=np.array([sum(p[k][field] for k in keys) for field in ('one_thread_s','eight_threads_s')])
    ax.barh(labels,vals,left=left,color=color,label=name,height=.55)
    left+=vals
for y,val in enumerate(left):ax.text(val+2,y,f'{val:.2f} s',va='center',weight='bold')
ax.invert_yaxis();ax.set_xlim(0,260);ax.set_xlabel('Forward nonlinear solve + objective + full 12-parameter gradient [wall seconds]')
ax.grid(axis='x',alpha=.2);ax.set_axisbelow(True)
ax.legend(loc='upper center',bbox_to_anchor=(.45,-.31),ncol=2,frameon=False,fontsize=9)
ax.set_title('Deer: same 313,594 DOF problem, 6.93x observed speedup',weight='bold',pad=16)
x=np.arange(2);records={r['threads']:r for r in d['main_production_rows']}
w=[records[i]['peak_working_set_GiB'] for i in (1,8)]
c=[records[i]['peak_private_commit_GiB'] for i in (1,8)]
ax2.bar(x-.18,w,.34,label='Peak resident working set',color='#43729c')
ax2.bar(x+.18,c,.34,label='Peak private commit (not resident RAM)',color='#c89b3c')
for pos,vals in [(x-.18,w),(x+.18,c)]:
    for xp,v in zip(pos,vals):ax2.text(xp,v+.04,f'{v:.3f}',ha='center',fontsize=9)
ax2.set_xticks(x,labels);ax2.set_ylabel('GiB');ax2.set_ylim(0,3.25);ax2.grid(axis='y',alpha=.2);ax2.set_axisbelow(True)
ax2.legend(loc='upper left',frameon=False,fontsize=9)
fig.text(.02,.022,'Same mesh, FP64, 40,000 ROI points and nonlinear residual threshold 2e-14; 3 Newton updates each.\nOne production measurement per setting. BLAS = 1; BELOW_NORMAL priority; no CPU affinity pinning.\nOther host work: 0.765 / 0.806 mean logical cores. These are local CPU measurements, not A100 benchmarks.',fontsize=9,color='#414141')
fig.subplots_adjust(left=.21,right=.95,top=.91,bottom=.17,hspace=.9)
fig.savefig(out/'production_cpu_profile.png',dpi=170)
fig.savefig(out/'production_cpu_profile.pdf')
plt.close(fig)
print(json.dumps({'PNG':str(out/'production_cpu_profile.png'),'PDF':str(out/'production_cpu_profile.pdf')}))

