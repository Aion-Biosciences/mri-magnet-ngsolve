"""Saved-array postprocessing only: no solver imports, meshing or field evaluation."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'
import csv,datetime,hashlib,json,pathlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=pathlib.Path(__file__).resolve().parents[1]
MAIN=ROOT/'runs/20261023T064754449729Z'
DIAG=ROOT/'runs/20261023T065031279744Z'
AUDIT=ROOT/'runs/20261023T070216017717Z'
OUT=ROOT/'results';OUT.mkdir(exist_ok=True)
FIG=ROOT/'figures';FIG.mkdir(exist_ok=True)
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False),encoding='utf-8')
rad=read(MAIN/'radia.json');fem=read(MAIN/'fem.json');diag=read(DIAG/'result.json')['checks']
datasets=[('FEM P2 coarse',fem['metrics'],np.load(MAIN/'fem_ROI.npz')),
          ('Radia h=2 mm',rad['first']['metrics'],np.load(MAIN/'radia_ROI.npz')),
          ('FEM P3 diagnostic',diag['FEM_order3']['metrics'],np.load(DIAG/'fem_order3/fem_ROI.npz')),
          ('Radia h=1 mm diagnostic',diag['Radia_1mm']['metrics'],np.load(DIAG/'radia_1mm_ROI.npz'))]
rows=[]
for label,m,data in datasets:
    rows.append(dict(case=label,mean_mT=1000*m['mean_B_T'],CV_ppm=m['RMS_ppm'],center_Bx_mT=1000*m['center_Bx_Bz_T'][0],center_Bz_mT=1000*m['center_Bx_Bz_T'][1],center_magnitude_mT=1000*m['center_Bmag_T']))
with (OUT/'field_metrics.csv').open('w',encoding='utf-8',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
def difference(a,b):
    ad,bd=a[2],b[2];assert np.array_equal(ad['P_m'],bd['P_m']);assert np.array_equal(ad['weights'],bd['weights'])
    w=ad['weights'].ravel();diff=ad['B_T']-bd['B_T'];am=a[1]['mean_B_T'];bm=b[1]['mean_B_T']
    ppm_a=(np.linalg.norm(ad['B_T'],axis=1)-am)/am*1e6;ppm_b=(np.linalg.norm(bd['B_T'],axis=1)-bm)/bm*1e6
    return {'comparison':a[0]+' minus '+b[0], 'mean_difference_T':am-bm,'relative_mean_difference_percent':100*(am-bm)/bm,
            'CV_difference_ppm':a[1]['RMS_ppm']-b[1]['RMS_ppm'],
            'weighted_vector_difference_RMS_T':float(np.sqrt(w@np.sum(diff**2,axis=1))),
            'max_abs_component_difference_T':float(np.max(np.abs(diff))),
            'normalized_residual_map_difference_RMS_ppm':float(np.sqrt(w@((ppm_a-ppm_b)**2))),
            'center_difference_T':(ad['center_B_T']-bd['center_B_T']).tolist(),
            'interpretation':'Difference of two unconverged numerical approximations, not an error bound.'}
comparisons={'coarse':difference(datasets[1],datasets[0]),'diagnostic':difference(datasets[3],datasets[2])}
load=[]
for d in (MAIN,DIAG,AUDIT):
    host=read(d/'host_load.json');proc=read(d/'process.json');result=read(d/'result.json');samples=host['samples'];cpu=[s['system_cpu_percent_all_logical_CPUs'] for s in samples]
    other=[r for r in host['top_other_process_CPU_deltas'] if r['pid']!=0]
    load.append({'run_id':d.name,'wall_s':proc['elapsed_process_wall_s'],'sampled_process_tree_peak_RSS_MiB':proc['peak_sampled_process_tree_RSS_bytes']/2**20,
                 'worker_OS_peak_working_set_MiB':result['memory']['peak_wset']/2**20,'worker_OS_peak_commit_MiB':result['memory']['peak_pagefile']/2**20,
                 'logical_CPUs':host['logical_CPUs'],'CPU_all_logical_mean_percent':float(np.mean(cpu)),'CPU_all_logical_range_percent':[min(cpu),max(cpu)],
                 'minimum_available_RAM_GiB':min(s['available_RAM_bytes'] for s in samples)/2**30,
                 'top_other_process_CPU_deltas_excluding_Idle':other,'n_load_samples':len(samples),
                 'limitation':'CPU deltas only available for accessible processes alive at both endpoints; no isolation claim. RSS tree sampled about 0.1s, load about 0.5s.',
                 'exit_code':proc['exit_code'],'termination_reason':proc['termination_reason']})
manifest=read(ROOT/'metadata/source_manifest.json');checks=[]
for row in manifest:
    source=pathlib.Path(row['source']);copy=ROOT/row['copy'];original_hash=hashlib.sha256(source.read_bytes()).hexdigest();copy_hash=hashlib.sha256(copy.read_bytes()).hexdigest()
    checks.append({'source':str(source),'recorded_sha256':row['sha256'],'current_sha256':original_hash,'copy_sha256':copy_hash,'unchanged':row['sha256']==original_hash==copy_hash})
assert all(r['unchanged'] for r in checks)
save(ROOT/'metadata/source_integrity_after_run.json',{'checked_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'files':checks,'all_unchanged':True})
summary={'status':'COMPLETED_COARSE_COMPARISON_AND_BOUNDED_DIAGNOSTICS','field_metrics':rows,'comparisons':comparisons,'resource_and_host_load':load,
         'material_response_audit':read(OUT/'material_audit_corrected.json')['checks'],
         'all_original_reference_files_unchanged':True,'no_final_accuracy_acceptance':True,'no_speedup_claim':True,
         'reuse_update_verified':diag['reuse_update']['updated_field_evaluator_matches_fresh'],
         'review_correction':'An intermediate message incorrectly suspected missing air-near maxh. The original saved implementation already sets 0.0048 m. Byte hashes matched; no semantic code edit or extra solver run resulted.',
         'historical_input_status':'inputs/case.json records preparation state; actual release is inputs/execution_release.json and actual outcomes are runs/*/result.json.'}
save(OUT/'summary.json',summary)
save(ROOT/'metadata/current_status.json',{'status':summary['status'],'report':'COMPARISON_REPORT.md','summary':'results/summary.json','run_ids':[MAIN.name,DIAG.name,AUDIT.name]})
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'savefig.dpi':180})
fig,axs=plt.subplots(2,2,figsize=(12,5.8),layout='constrained');lo=min(np.min(np.linalg.norm(d[2]['B_T'],axis=1)*1000) for d in datasets);hi=max(np.max(np.linalg.norm(d[2]['B_T'],axis=1)*1000) for d in datasets)
for ax,(label,m,data) in zip(axs.flat,datasets):
    p=data['P_m'][::4]*1000;b=np.linalg.norm(data['B_T'],axis=1)[::4]*1000
    art=ax.scatter(p[:,0],p[:,1],c=b,cmap='viridis',vmin=lo,vmax=hi,s=4,rasterized=True)
    ax.set(xlabel='x [mm]',ylabel='z [mm]',xlim=(-5.2,5.2),ylim=(16.9,19.1),title=f"{label}\nmean {1000*m['mean_B_T']:.4f} mT | CV {m['RMS_ppm']:.1f} ppm")
fig.colorbar(art,ax=axs,label='Total |B| [mT]',shrink=.85)
fig.suptitle('Fixed magnetization, all six magnets, identical 40,000-point ROI\nCoarse numerical comparisons: neither solution is certified converged',fontsize=13)
fig.savefig(FIG/'ROI_total_field.png');plt.close(fig)
fig,axs=plt.subplots(1,2,figsize=(12,4),layout='constrained')
colors=['#d95f02','#1b9e77','#7570b3','#2677b9']
for (label,m,data),color in zip(datasets,colors):
    indices=np.r_[np.arange(99,-1,-1)*400+200,np.arange(100)*400]
    x=data['P_m'][indices,0]*1000;v=np.linalg.norm(data['B_T'][indices],axis=1)
    axs[0].plot(x,v*1000,label=label,color=color,lw=1.3)
    axs[1].plot(x,(v/m['mean_B_T']-1)*1e6,label=label,color=color,lw=1.3)
axs[0].set(xlabel='x [mm] at z=18 mm',ylabel='Total |B| [mT]',title='Absolute field on the central horizontal line')
axs[1].set(xlabel='x [mm] at z=18 mm',ylabel='Deviation from area mean [ppm]',title='No removal of a linear trend')
for ax in axs:ax.grid(alpha=.2);ax.legend(fontsize=8)
fig.savefig(FIG/'ROI_centerline.png');plt.close(fig)
fig,axs=plt.subplots(2,3,figsize=(14,5),layout='constrained')
for j,d in enumerate((MAIN,DIAG,AUDIT)):
    samples=read(d/'host_load.json')['samples'];t=[s['elapsed_s'] for s in samples]
    axs[0,j].plot(t,[s['system_cpu_percent_all_logical_CPUs'] for s in samples]);axs[0,j].set(title=['Main comparison','Bounded diagnostics','Saved-state material audit'][j],ylabel='Host CPU [% of all logical CPUs]')
    axs[1,j].plot(t,[s['run_tree_RSS_bytes']/2**20 for s in samples]);axs[1,j].set(xlabel='Process wall time [s]',ylabel='Run process tree RSS [MiB]')
fig.suptitle('Observed host load and memory (single-thread solver; no isolated benchmark)')
fig.savefig(FIG/'host_load_memory.png');plt.close(fig)
print(json.dumps(summary,indent=2,ensure_ascii=True))
