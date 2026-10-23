"""Only process saved arrays for the bounded convergence extension."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import ast,csv,datetime,hashlib,json,pathlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=pathlib.Path(__file__).resolve().parents[1];ADD=ROOT/'refinement_20261023'
MAIN=ROOT/'runs/20261023T064754449729Z';DIAG=ROOT/'runs/20261023T065031279744Z'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def save(p,d):p.write_text(json.dumps(d,indent=2,ensure_ascii=False),encoding='utf-8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def newrun(mode):
    candidates=[p for p in (ADD/'runs').glob('*_'+mode) if (p/'result.json').exists() and read(p/'result.json')['status']=='completed']
    if len(candidates)!=1:raise RuntimeError('Expected one completed '+mode+' run')
    return candidates[0]
FEM=newrun('fem');RAD=newrun('radia')
femfine=read(FEM/'result.json')['FEM'];radfine=read(RAD/'result.json')['Radia'];diag=read(DIAG/'result.json')['checks'];oldrad=read(MAIN/'radia.json')
cases=[('FEM P3 coarse',diag['FEM_order3']['metrics'],DIAG/'fem_order3/fem_ROI.npz'),
       ('FEM P3 production mesh',femfine['metrics'],FEM/'fem_ROI.npz'),
       ('Radia BDM1 2 mm',oldrad['first']['metrics'],MAIN/'radia_ROI.npz'),
       ('Radia BDM1 1 mm',diag['Radia_1mm']['metrics'],DIAG/'radia_1mm_ROI.npz'),
       ('Radia BDM1 0.5 mm',radfine['metrics'],RAD/'radia_ROI.npz')]
arrays=[];rows=[];validation=[]
for label,m,path in cases:
    a=np.load(path);p=a['P_m'];w=a['weights'].ravel();b=a['B_T'];center=a['center_B_T'];assert b.shape==(40000,2) and np.isfinite(b).all() and abs(w.sum()-1)<1e-12
    mag=np.linalg.norm(b,axis=1);mean=float(w@mag);cv=float(np.sqrt(w@((mag-mean)**2))/mean*1e6)
    assert abs(mean-m['mean_B_T'])<1e-13 and abs(cv-m['RMS_ppm'])<1e-5
    arrays.append({'P':p,'w':w,'B':b,'center':center,'mag':mag,'mean':mean,'CV':cv,'ppm':(mag/mean-1)*1e6})
    rows.append({'case':label,'mean_mT':mean*1000,'CV_ppm':cv,'center_Bx_mT':center[0]*1000,'center_Bz_mT':center[1]*1000,'center_Bmag_mT':float(np.linalg.norm(center))*1000})
    validation.append({'case':label,'array_path':str(path),'recomputed_mean_T':mean,'recomputed_CV_ppm':cv,'matches_saved_metrics':True})
def diff(i,j):
    a,b=arrays[i],arrays[j];assert np.array_equal(a['P'],b['P']) and np.array_equal(a['w'],b['w']);v=a['B']-b['B'];d=a['mean']-b['mean'];pm=a['ppm']-b['ppm']
    return {'comparison':cases[i][0]+' minus '+cases[j][0],'mean_difference_mT':1000*d,'relative_mean_difference_percent':100*d/b['mean'],
            'CV_difference_ppm':a['CV']-b['CV'],'vector_RMS_difference_mT':float(np.sqrt(a['w']@np.sum(v*v,axis=1)))*1000,
            'max_abs_vector_component_difference_mT':float(np.max(np.abs(v)))*1000,'normalized_distribution_RMS_difference_ppm':float(np.sqrt(a['w']@(pm*pm))),
            'normalized_distribution_max_abs_difference_ppm':float(np.max(np.abs(pm))),
            'center_difference_mT':((a['center']-b['center'])*1000).tolist(),'not_an_error_bound':True}
comparisons={'FEM_mesh_refinement':diff(0,1),'Radia_2mm_vs_FEM':diff(2,1),'Radia_1mm_vs_FEM':diff(3,1),'Radia_0p5mm_vs_FEM':diff(4,1),
             'Radia_1mm_minus_2mm':diff(3,2),'Radia_0p5mm_minus_1mm':diff(4,3)}
resources=[]
for run in sorted((ADD/'runs').iterdir()):
    if not run.is_dir():continue
    pr=read(run/'process.json');r=read(run/'result.json');h=read(run/'host_load.json');cpu=[v['system_cpu_percent_all_logical_CPUs'] for v in h['samples']]
    resources.append({'run_id':run.name,'mode':pr['mode'],'wall_s':pr['elapsed_process_wall_s'],'exit_code':pr['exit_code'],'termination_reason':pr['termination_reason'],
        'sampled_tree_peak_RSS_MiB':pr['peak_sampled_process_tree_RSS_bytes']/2**20,'worker_OS_peak_working_set_MiB':r['memory']['peak_wset']/2**20,
        'worker_OS_peak_commit_MiB':r['memory']['peak_pagefile']/2**20,'system_CPU_sample_mean_percent':float(np.mean(cpu)),
        'system_CPU_sample_max_percent':max(cpu),'minimum_available_RAM_GiB':min(v['available_RAM_bytes'] for v in h['samples'])/2**30,
        'other_process_deltas':h['top_other_process_CPU_deltas'],'threads_inside_TaskManager':r.get('ngsolve_threads_inside_TaskManager'),
        'completed_physics_and_saved_results':r['status']=='completed'})
receipt={'status':'RECOVERED_WITHOUT_RESOLVE','run':str(FEM),'exit_code':read(FEM/'process.json')['exit_code'],
    'failure_stage':'Final console json.dumps after result.json, mesh, solution, ROI arrays were saved',
    'exception':'TypeError: Object of type ndarray is not JSON serializable',
    'validation':validation[1],'nonlinear_residual':femfine['nonlinear_history'][-1]['relative_residual'],
    'action':'Changed only final console print to scalar status receipt; no second FEM solve; kept original exit code and traceback.'}
save(ADD/'metadata/FEM_output_recovery.json',receipt)
source=[]
for source_manifest,base in [(ROOT/'metadata/source_manifest.json',ROOT),(ADD/'metadata/source_manifest.json',ADD)]:
    for r in read(source_manifest):
        ok=sha(pathlib.Path(r['source']))==r['sha256']==sha(base/r['copy']);assert ok;source.append({'source':r['source'],'sha256':r['sha256'],'unchanged':True})
save(ADD/'metadata/source_integrity_after_run.json',source)
with (ADD/'results/field_metrics.csv').open('w',encoding='utf-8',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
summary={'status':'COMPLETED_BOUNDED_REFINEMENT','field_metrics':rows,'comparisons':comparisons,'new_FEM':femfine,'new_Radia':radfine,
         'resources':resources,'saved_array_checks':validation,'FEM_process_error_recovered':receipt,
         'source_files_unchanged':len(source),'same_order_axes':{'FEM':'P3, coarse vs saved production mesh','Radia':'BDM1, 2/1/0.5 mm'},
         'no_further_refinement_or_optimization':True,'same_BH_Br_ROI':True,'not_final_accuracy_acceptance':True,'no_speed_ratio':True}
save(ADD/'results/summary.json',summary)
np.savez_compressed(ADD/'results/comparison_fields.npz',points_m=arrays[1]['P'],weights=arrays[1]['w'],FEM_B_T=arrays[1]['B'],Radia_2mm_B_T=arrays[2]['B'],Radia_1mm_B_T=arrays[3]['B'],Radia_0p5mm_B_T=arrays[4]['B'],
    Radia_2mm_minus_FEM_ppm=arrays[2]['ppm']-arrays[1]['ppm'],Radia_1mm_minus_FEM_ppm=arrays[3]['ppm']-arrays[1]['ppm'],Radia_0p5mm_minus_FEM_ppm=arrays[4]['ppm']-arrays[1]['ppm'])
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'savefig.dpi':180})
fig,axs=plt.subplots(1,3,figsize=(13,4.3),layout='constrained');hs=np.array([2,1,.5]);rs=rows[2:]
axs[0].plot(hs,[r['mean_mT'] for r in rs],'o-',label='Radia BDM1');axs[0].axhline(rows[1]['mean_mT'],color='black',ls='--',label='FEM P3 production mesh');axs[0].set(ylabel='ROI mean |B| [mT]')
axs[1].plot(hs,[r['CV_ppm'] for r in rs],'o-');axs[1].axhline(rows[1]['CV_ppm'],color='black',ls='--');axs[1].set(ylabel='CV [ppm]')
axs[2].plot(hs,[comparisons[k]['vector_RMS_difference_mT'] for k in ['Radia_2mm_vs_FEM','Radia_1mm_vs_FEM','Radia_0p5mm_vs_FEM']],'o-');axs[2].set(ylabel='Vector RMS difference from FEM [mT]')
for ax in axs:ax.set(xlabel='Radia maximum iron element size [mm]');ax.set_xticks(hs);ax.invert_xaxis();ax.grid(alpha=.2)
axs[0].legend(fontsize=8);fig.suptitle('Same BDM1 order, nonlinear law, fixed magnetization and 40,000-point ROI\nTrend only: FEM reference and Radia results are not certified exact')
fig.savefig(ADD/'figures/refinement_trend.png');plt.close(fig)
fig,axs=plt.subplots(1,2,figsize=(12,4),layout='constrained');colors=['#999999','#111111','#e69500','#168b82','#3163aa']
indices=np.r_[np.arange(99,-1,-1)*400+200,np.arange(100)*400]
for (label,_,_),a,c in zip(cases,arrays,colors):
    axs[0].plot(a['P'][indices,0]*1000,a['mag'][indices]*1000,label=label,color=c,lw=1.3)
    axs[1].plot(a['P'][indices,0]*1000,a['ppm'][indices],label=label,color=c,lw=1.3)
for ax in axs:ax.set(xlabel='x [mm], z=18 mm');ax.grid(alpha=.2);ax.legend(fontsize=7)
axs[0].set(ylabel='Total |B| [mT]',title='Absolute field');axs[1].set(ylabel='Deviation from own area mean [ppm]',title='No linear detrending')
fig.savefig(ADD/'figures/centerline_refinement.png');plt.close(fig)
fig,axs=plt.subplots(3,1,figsize=(10,7),layout='constrained');vmax=max(np.max(np.abs(arrays[i]['ppm']-arrays[1]['ppm'])) for i in (2,3,4))
for ax,i in zip(axs,(2,3,4)):
    a=arrays[i];p=a['P'][::4]*1000;d=(a['ppm']-arrays[1]['ppm'])[::4];art=ax.scatter(p[:,0],p[:,1],c=d,s=4,cmap='RdBu_r',vmin=-vmax,vmax=vmax)
    ax.set(xlabel='x [mm]',ylabel='z [mm]',title=cases[i][0]+' minus FEM P3 production mesh',ylim=(16.9,19.1))
fig.colorbar(art,ax=axs,label='Difference of normalized field maps [ppm]');fig.savefig(ADD/'figures/normalized_map_difference.png');plt.close(fig)
fig,axs=plt.subplots(2,2,figsize=(12,5),layout='constrained')
for j,run in enumerate((FEM,RAD)):
    s=read(run/'host_load.json')['samples'];t=[v['elapsed_s'] for v in s];axs[0,j].plot(t,[v['system_cpu_percent_all_logical_CPUs'] for v in s]);axs[0,j].set(title='FEM production mesh' if j==0 else 'Radia 0.5 mm',ylabel='Host CPU [% all logical CPUs]')
    axs[1,j].plot(t,[v['run_tree_RSS_bytes']/2**20 for v in s]);axs[1,j].set(xlabel='Process wall time [s]',ylabel='Process tree RSS [MiB]')
fig.savefig(ADD/'figures/resources.png');plt.close(fig)
print(json.dumps({'field_metrics':rows,'comparisons':comparisons,'resources':resources,'Radia_timing':radfine['timing_s'],'Radia_mesh':radfine['mesh'],'Radia_iterations':radfine['nonlinear_iterations'],'Radia_residual':radfine['nonlinear_residual']},indent=2))
