"""Pure local postprocessing; no FE solve, changes to candidate or hidden refit."""
import csv,json,datetime,shutil,sys,hashlib
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse
R=Path(__file__).resolve().parent;F=R/'final_inner32_z50'
if not F.exists():shutil.copytree(R/'returned/deliverables_inner32_z50',F)
(F/'plots').mkdir(exist_ok=True)
audit=json.loads((R/'CASE_CHANGE_AUDIT.json').read_text())
for name,values in audit['changed_files'].items():values['after']=hashlib.sha256((R/'payload'/name).read_bytes()).hexdigest()
(R/'CASE_CHANGE_AUDIT.json').write_text(json.dumps(audit,indent=2)+'\n')
for n in ['environment_readiness.json','CASE_CHANGE_AUDIT.json','DEER_RETURN_VERIFIED.json']:shutil.copy2(R/n,F/n)
for n in ['test_affine_objective.py','deploy_new.py']:shutil.copy2(R/n,F/'reference'/n)
tp=F/'reference/test_affine_objective.py';ts=tp.read_text().replace("R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'payload/code'))", "R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'code'))").replace("R/'payload/reference/objective_unit_tests.json'", "R/'reference/objective_unit_tests_retest.json'").replace("R/'payload/config/case.json'","R/'config/case.json'");tp.write_text(ts)
def load(p):return json.loads(p.read_text(encoding='utf8'))
def save(p,d):p.write_text(json.dumps(d,indent=2,allow_nan=False)+'\n',encoding='utf8')
sys.path.insert(0,str(F/'code'));from roundoff_gate import accepted
o=load(F/'results/optimizer_result.json');v={c:load(F/'results'/('validation_'+c+'.json')) for c in ['base','refined','expanded']};b=v['base'];i=load(F/'results/initial_metrics.json');c=load(F/'config/case.json');summary=load(F/'COMPUTATION_SUMMARY.json')
assert c['ROI']['center_mm']==[0.,50.] and all(x['ROI']['center_mm']==[0.,50.] for x in [i]+list(v.values()))
assert i['full_components_xz']==[1.]*32+[0.]*32
for suffix in ['initial','final']:
 data=np.load(F/'results'/f'{suffix}_ROI_map.npz');assert np.isclose(data['z_mm'].min(),49.) and np.isclose(data['z_mm'].max(),51.)
assert all(x['mean_B_T']>=.040 and x['strength_constraints_passed'] for x in v.values())
assert all(x['state_solve']['final_relative_residual']<2e-14 or (x['state_solve'].get('roundoff_limited_accepted',False) and accepted(x['state_solve']['roundoff_evidence'])) for x in v.values())
states={k:load(F/'job_states'/('validation_'+k+'.json')) for k in v}
ends=[datetime.datetime.fromisoformat(s['UTC']) for s in states.values()];starts=[e-datetime.timedelta(seconds=s['external_s']) for e,s in zip(ends,states.values())]
s=dict(status='PRACTICAL_CONVERGENCE_INDEPENDENTLY_VALIDATED',initial=i,final={k:b[k] for k in ['mean_B_T','center_Bmag_T','RMS_ppm','weighted_RMS_ppm','residual_RMS_ppm','slope_RMS_ppm','gx_T_per_m','gz_T_per_m','sampled_p2p_mean_ppm']},iterations=o['callback_iterations'],evaluations=o['objective_evaluations'],stop_reason=o['stop_reason'],strict_KKT_passed=o['solver_success'],KKT=b['constrained_KKT'],mean_floor_T=.040,slope_weight=.1,optimization_validation_criticalpath_s=summary['optimization_validation_criticalpath_s'],optimizer_s=o['elapsed_optimizer_s'],validation_criticalpath_s=(max(ends)-min(starts)).total_seconds(),validation_jobs_sum_s=sum(x['external_s'] for x in states.values()),validation_sum_peak_GiB=sum(x['peak_RSS_GiB'] for x in states.values()),validations={k:{name:x[name] for name in ['ndof','mean_B_T','center_Bmag_T','RMS_ppm','weighted_RMS_ppm','residual_RMS_ppm','slope_RMS_ppm','gx_T_per_m','gz_T_per_m','state_solve','validation_wall_s']} for k,x in v.items()},checks=dict(mean_all_pass=True,strength_all_pass=True,FEM_all_pass=True,cold_warm_weighted_ppm=b['weighted_RMS_ppm']-o['best_feasible']['weighted_RMS_ppm'],cold_warm_mean_mT=(b['mean_B_T']-o['best_feasible']['mean_B_T'])*1000),geometry_removed_ids=list(range(35,43)),remaining_inner_count=32,symmetric_pairs=16)
if (F/'FEASIBILITY_RESTORATION.json').exists():
 pre=load(F/'reference/prerestoration_validation_base.json')
 s['checks'].update(cold_warm_weighted_ppm=pre['weighted_RMS_ppm']-o['best_feasible']['weighted_RMS_ppm'],cold_warm_mean_mT=(pre['mean_B_T']-o['best_feasible']['mean_B_T'])*1000,cold_warm_scope='Original practical checkpoint before feasibility restoration')
 s['feasibility_restoration']=load(F/'FEASIBILITY_RESTORATION.json');s['status']='PRACTICAL_CONVERGENCE_PLUS_FEASIBILITY_RESTORATION_INDEPENDENTLY_VALIDATED'
save(F/'FINAL_SUMMARY.json',s)
g=c['geometry_mm'];mag=c['magnet'];n=32;cx,cz=c['ROI']['center_mm'];assert cz==50.
with (F/'results/final_magnets.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['original_id','x_mm','z_mm','angle_deg_from_right','strength','source_x','source_z'])
 for j,(x,z) in enumerate(g['inner_centers_xz_mm']):w.writerow([g['inner_original_ids_1based'][j],x,z,b['angles_deg'][j],b['strengths'][j],b['full_components_xz'][j],b['full_components_xz'][n+j]])
fig,axs=plt.subplots(2,2,figsize=(11,8),layout='constrained')
hist=load(F/'results/history.json');feasible=[x for x in hist if x['feasible']]
for key,label in [('weighted_RMS_ppm','Weighted RMS'),('residual_RMS_ppm','Residual RMS'),('slope_RMS_ppm','Slope RMS')]:axs[0,0].plot([x['iteration'] for x in feasible],[x[key] for x in feasible],label=label)
axs[0,0].set(xlabel='Iteration (feasible states only)',ylabel='ppm',yscale='log',title='Affine residual + 0.1 x slope variance');axs[0,0].legend(fontsize=8);axs[0,0].grid(alpha=.2)
axs[0,1].plot([x['iteration'] for x in feasible],[x['mean_mT'] for x in feasible]);axs[0,1].axhline(40,color='red',ls='--');axs[0,1].set(xlabel='Iteration',ylabel='Area mean |B| (mT)',title='Hard mean-field constraint')
for ax,kind in zip(axs[1],['initial','final']):
 data=np.load(F/'results'/f'{kind}_ROI_map.npz');m=i if kind=='initial' else b;xx,zz=data['x_mm'],data['z_mm'];bm=np.linalg.norm(data['vectors'],axis=-1);fit=m['affine_fit_at_ROI_center_T']+m['gx_T_per_m']*(xx-cx)*.001+m['gz_T_per_m']*(zz-cz)*.001
 residual=np.where(data['ellipse_mask'],(bm-fit)/m['mean_B_T']*1e6,np.nan)
 im=ax.pcolormesh(xx,zz,residual,shading='auto',cmap='coolwarm');fig.colorbar(im,ax=ax,label='Residual ppm');ax.set(xlabel='x (mm)',ylabel='z (mm)',title=kind.capitalize()+' after full affine fit')
fig.savefig(F/'plots/summary.png',dpi=180);plt.close(fig)
fig,ax=plt.subplots(figsize=(11,5),layout='constrained')
for name,col in [('steel_polygon','#b9c5cd'),('main_left_polygon','#e9b07b'),('main_right_polygon','#e9b07b')]:ax.add_patch(Polygon(g[name],facecolor=col,edgecolor='#364854'))
for j,(x,z) in enumerate(g['inner_centers_xz_mm']):
 ax.add_patch(Polygon([(x-1.5,z-1.5),(x+1.5,z-1.5),(x+1.5,z+1.5),(x-1.5,z+1.5)],facecolor='#d4e4df',edgecolor='black',lw=.4));theta=np.deg2rad(b['angles_deg'][j]);ax.arrow(x,z,2.5*np.cos(theta),2.5*np.sin(theta),head_width=.7,color='#087f8c',length_includes_head=True);ax.text(x,z+2.2,str(g['inner_original_ids_1based'][j]),ha='center',fontsize=6)
ax.add_patch(Ellipse((cx,cz),10,2,facecolor='none',edgecolor='red'));ax.set(xlim=(-50,50),ylim=(-14,cz+5),aspect='equal',xlabel='x (mm)',ylabel='z (mm)',title=f'32 inner magnets / outer10 / ROI{cz:g}; original IDs');fig.savefig(F/'plots/configuration.png',dpi=180);plt.close(fig)
save(F/'results/validation_differences.json',{k:{'mean_delta_mT':(x['mean_B_T']-b['mean_B_T'])*1000,'weighted_RMS_delta_ppm':x['weighted_RMS_ppm']-b['weighted_RMS_ppm'],'residual_RMS_delta_ppm':x['residual_RMS_ppm']-b['residual_RMS_ppm'],'CV_delta_ppm':x['RMS_ppm']-b['RMS_ppm']} for k,x in v.items()})
(F/'README_REPRODUCE.txt').write_text('32 inner magnets,16 symmetric pairs; original IDs31/32,35-42 absent. Outer magnets10deg, fixed original pivots. Full10x2mm ellipse at yoke+50mm. Allright+x strength1 initialization. Hard per-case mean|B|>=.040T, strengths0..3. Weighted affine residual objective lambda.1.\nReproduction: copy this folder to a NEW EBS directory; set existing runtime environment; run_ec2.py --mode validate --case base --threads 8. Independent refined/expanded in separate copies. Optimization24threads; BLAS1. Use fresh template payload and controller for full fresh optimization. No lifecycle operations or new infrastructure. See CASE_CHANGE_AUDIT.json.\nPractical plateau termination is distinguished from strict KKT; final independent validation must pass mean and FEM criteria. Existing gated roundoff fallback retained. This repeat includes no additional timing study or performance exploration.\n',encoding='utf8')
prior=load(R.parent/'ec2_2d_z60_outer10_inner32_mean40_slope01_20261026/final_inner32_affine/FINAL_SUMMARY.json')
keys=['mean_B_T','center_Bmag_T','RMS_ppm','weighted_RMS_ppm','residual_RMS_ppm','slope_RMS_ppm','gx_T_per_m','gz_T_per_m']
comparison={name:{k:rec[k] for k in keys} for name,rec in [('z60_initial',prior['initial']),('z60_final',prior['final']),('z50_initial',i),('z50_final',b)]}
save(F/'comparison_z60_z50.json',comparison)
with (F/'comparison_z60_z50.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=['case']+keys);w.writeheader();w.writerows(dict(case=name,**rec) for name,rec in comparison.items())
print(json.dumps(dict(final=s['final'],checks=s['checks'],stop_reason=s['stop_reason']),indent=2))
