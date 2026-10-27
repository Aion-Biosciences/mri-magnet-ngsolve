"""Create small numerical tables and scientific plots from collected completed runs."""
import csv,json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parent
snap=Path(json.loads((ROOT/'latest_snapshot.json').read_text())['path'])
completed=snap/'results/sweep_completed.json'
if not completed.exists():
    print('No completed baseline in this snapshot; no comparison plot made.');raise SystemExit(0)
rows=json.loads(completed.read_text());out=ROOT/'analysis';out.mkdir(exist_ok=True)
groups=[('Mesh load/save',['mesh_load','mesh_and_geometry_save']),
        ('FES / material / forms',['FES_preparation','material_and_forms']),
        ('Tangent + BDDC refresh',['tangent_and_BDDC_refresh']),
        ('Tangent with prior BDDC',['tangent_only_reusing_BDDC']),
        ('CG',['linear_CG']),
        ('Residuals / line search',['initial_source_residual','nonlinear_residual','line_search_residual']),
        ('ROI / axis',['basic_ROI_and_axis']),
        ('Checkpoint / outputs',['checkpoints_and_history','final_state_output']),
        ('Other',['unattributed_s'])]
summary=[];base=rows[0]['external']['external_wall_s']
for row in rows:
    r,e=row['result'],row['external'];t=r['timing_s']
    summary.append({'tag':r['tag'],'threads':e['threads'],'external_s':e['external_wall_s'],
        'entry_s':r['Python_entry_total_s'],'speedup_vs_T1':base/e['external_wall_s'],
        'peak_tree_GiB':e['peak_process_tree_RSS_bytes']/2**30,'center_mT':r['center_Bnorm_mT'],
        'mean_mT':r['ROI90']['mean_mT'],'CV_ppm':r['ROI90']['CV_ppm'],
        'Newton_updates':r['Newton_updates'],'CG_iterations':r['CG_iterations_total'],
        'timing_groups_s':{name:sum(r.get(k,0) if k=='unattributed_s' else t.get(k,0) for k in keys) for name,keys in groups},
        'reference_errors':e.get('reference_errors'),
        'native_timer_warning':'Unvalidated native diagnostics, not exclusive wall time. BDDC Finalize can exceed the whole run; do not use it as preconditioner seconds.',
        'native_BDDC_timers':{k:v for k,v in r['native_timers_final'].items() if 'bddc' in k.lower()}})
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
columns=['tag','threads','external_s','entry_s','speedup_vs_T1','peak_tree_GiB','center_mT','mean_mT','CV_ppm','Newton_updates','CG_iterations']
with (out/'summary.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,columns,extrasaction='ignore');w.writeheader();w.writerows(summary)
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
fig,ax=plt.subplots(figsize=(9,4.5));bottom=np.zeros(len(summary));x=np.arange(len(summary))
for name,_ in groups:
    y=np.array([s['timing_groups_s'][name] for s in summary]);ax.bar(x,y,bottom=bottom,label=name,width=.65);bottom+=y
ax.set_xticks(x,[s['tag'].replace('cold_lf_','') for s in summary]);ax.set_ylabel('Seconds from Python entry')
ax.set_title('Frozen p4 mesh: 1,113,497 DOF, cold zero state, BLAS = 1')
ax.legend(loc='upper left',bbox_to_anchor=(1.01,1),frameon=False,fontsize=8)
fig.tight_layout();fig.savefig(out/'wall_time_components.png',dpi=180,bbox_inches='tight');fig.savefig(out/'wall_time_components.svg',bbox_inches='tight');plt.close(fig)
if len({s['threads'] for s in summary})>1:
    first_by_t={}
    for s in summary:first_by_t.setdefault(s['threads'],s)
    selected=[first_by_t[t] for t in sorted(first_by_t)]
    fig,ax=plt.subplots(figsize=(6,4));ts=[s['threads'] for s in selected]
    ax.plot(ts,[s['speedup_vs_T1'] for s in selected],'o-',label='Measured')
    ax.plot(ts,ts,'--',color='.6',label='Ideal linear reference')
    ax.set(xlabel='NGSolve threads, separate physical cores',ylabel='External wall-time speedup',title='Cold p4 solve on the same mesh')
    ax.set_xticks(ts);ax.grid(alpha=.2);ax.legend(frameon=False);fig.tight_layout()
    fig.savefig(out/'thread_scaling.png',dpi=180);fig.savefig(out/'thread_scaling.svg');plt.close(fig)
print(json.dumps({'completed_runs':len(summary),'analysis':str(out),'latest':summary[-1]},indent=2))
