"""Summarize measured FD throughput and h sensitivity; never certify stationarity."""
import csv,json,re
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parent
snap=Path(json.loads((ROOT/'latest_snapshot.json').read_text())['path'])
out=ROOT/'analysis';out.mkdir(exist_ok=True)
results=[];sensitivity=[]
for p in sorted((snap/'results/fd').glob('*/result.json')):
    r=json.loads(p.read_text())
    if not r['completed']:continue
    tag=p.parent.name
    cpu_seconds=0.;os_peak=0.
    for timing in p.parent.glob('*_time.txt'):
        text=timing.read_text()
        for label in ['User time','System time']:
            match=re.search(label+r' \(seconds\): ([\d.]+)',text)
            if match:cpu_seconds+=float(match[1])
        match=re.search(r'Maximum resident set size \(kbytes\): (\d+)',text)
        if match:os_peak=max(os_peak,int(match[1])*1024/2**30)
    results.append({'tag':tag,'processes':r['processes'],'threads':r['threads'],
        'jobs':r['PDE_jobs'],'warm_start':r['warm_start'],'component_step':r['component_step'],
        'batch_seconds':r['elapsed_s'],'jobs_per_hour':r['jobs_per_hour'],
        'peak_concurrent_GiB':r['peak_concurrent_tree_RSS_bytes']/2**30,
        'mean_busy_CPU_cores':cpu_seconds/r['elapsed_s'],'max_worker_OS_peak_GiB':os_peak,
        'cohort':'pilot' if r['PDE_jobs']==4 else 'representative','variables':r['variables']})
    for variable,values in r['point_gradient_Jacobian_uT_per_mm_per_q'].items():
        for halfstep,row in zip(r['point_half_steps_mm'],values):
            for axis,value in zip('xyz',row):
                sensitivity.append({'tag':tag,'component_step':r['component_step'],'variable':int(variable),
                    'evaluation':'raw_central_spatial_difference','spatial_halfstep_or_radius_mm':halfstep,
                    'axis':axis,'Jacobian_uT_per_mm_per_q':value})
    q=p.parent/'recovery_diagnostics.json'
    if q.exists():
        rec=json.loads(q.read_text())
        for variable,values in rec['recovered_gradient_Jacobian_uT_per_mm_per_q'].items():
            for radius,row in zip([1.,2.,3.],values):
                for axis,value in zip('xyz',row):
                    sensitivity.append({'tag':tag,'component_step':r['component_step'],'variable':int(variable),
                        'evaluation':'local_vector_polynomial_recovery','spatial_halfstep_or_radius_mm':radius,
                        'axis':axis,'Jacobian_uT_per_mm_per_q':value})
if not results:
    print('No completed FD batch in latest snapshot');raise SystemExit(0)
for name,rows in [('FD_performance',results),('FD_sensitivity',sensitivity)]:
    (out/(name+'.json')).write_text(json.dumps(rows,indent=2)+'\n')
    with (out/(name+'.csv')).open('w',newline='') as f:
        writer=csv.DictWriter(f,rows[0].keys());writer.writeheader();writer.writerows(rows)
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
for cohort in ['pilot','representative']:
    selected=sorted([r for r in results if r['component_step']==1e-3 and r['cohort']==cohort],key=lambda r:(r['warm_start'],r['processes']))
    if not selected:continue
    fig,ax=plt.subplots(figsize=(8,4.5));x=np.arange(len(selected))
    bars=ax.bar(x,[r['jobs_per_hour'] for r in selected],color=['#2b6f8e' if r['warm_start'] else '#778286' for r in selected])
    ax.bar_label(bars,labels=[f"{r['jobs_per_hour']:.1f}" for r in selected],padding=3)
    ax.margins(y=.16)
    ax.set_xticks(x,[f"{r['processes']} x {r['threads']}\n"+('warm' if r['warm_start'] else 'cold') for r in selected])
    ax.set(xlabel='Processes x NGSolve threads (BLAS = 1)',ylabel='Completed PDE evaluations per hour',
        title=f"Same {selected[0]['jobs']} finite-difference candidates on frozen p4 mesh")
    ax.text(.01,-.25,'Warm: every candidate starts from the same converged base potential.\nMeasured subset; a complete 42-column Jacobian is not evaluated.',transform=ax.transAxes,fontsize=8)
    fig.tight_layout();fig.savefig(out/f'FD_{cohort}_throughput.png',dpi=180,bbox_inches='tight');fig.savefig(out/f'FD_{cohort}_throughput.svg',bbox_inches='tight');plt.close(fig)
quality={'status':'measurement_summary_not_physical_certification','completed_batches':len(results),
    'limitations':['Initial pilot tests two actual variables; full Jacobian not measured unless explicitly listed.',
        'Comparison gates check identical-candidate numerical equivalence, not discretization-independent full-gradient zero.',
        'Cold/warm, process scaling and perturbation-size differences are separated in raw tables.']}
(out/'FD_quality_scope.json').write_text(json.dumps(quality,indent=2)+'\n')
print(json.dumps({'completed_batches':len(results),'latest':results[-1]}))
