"""Pure local postprocessing; no FE solve, changes to candidate or hidden refit."""
import csv,json,datetime,shutil,sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse
R=Path(__file__).resolve().parent;F=R/'final_inner32_affine'
if not F.exists():shutil.copytree(R/'returned/deliverables_inner32_affine',F)
(F/'plots').mkdir(exist_ok=True)
for n in ['environment_readiness.json','SOURCE_UNCHANGED.json','DEER_RETURN_VERIFIED.json']:shutil.copy2(R/n,F/n)
for n in ['test_affine_objective.py','finish_code.py','deploy_new.py']:shutil.copy2(R/n,F/'reference'/n)
tp=F/'reference/test_affine_objective.py';ts=tp.read_text().replace("R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'payload/code'))", "R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'code'))").replace("R/'payload/reference/objective_unit_tests.json'", "R/'reference/objective_unit_tests_retest.json'");tp.write_text(ts)
def load(p):return json.loads(p.read_text(encoding='utf8'))
def save(p,d):p.write_text(json.dumps(d,indent=2,allow_nan=False)+'\n',encoding='utf8')
sys.path.insert(0,str(F/'code'));from roundoff_gate import accepted
o=load(F/'results/optimizer_result.json');v={c:load(F/'results'/('validation_'+c+'.json')) for c in ['base','refined','expanded']};b=v['base'];i=load(F/'results/initial_metrics.json');c=load(F/'config/case.json');summary=load(F/'COMPUTATION_SUMMARY.json')
assert all(x['mean_B_T']>=.040 and x['strength_constraints_passed'] for x in v.values())
assert all(x['state_solve']['final_relative_residual']<2e-14 or (x['state_solve'].get('roundoff_limited_accepted',False) and accepted(x['state_solve']['roundoff_evidence'])) for x in v.values())
states={k:load(F/'job_states'/('validation_'+k+'.json')) for k in v}
ends=[datetime.datetime.fromisoformat(s['UTC']) for s in states.values()];starts=[e-datetime.timedelta(seconds=s['external_s']) for e,s in zip(ends,states.values())]
s=dict(status='PRACTICAL_CONVERGENCE_INDEPENDENTLY_VALIDATED',initial=i,final={k:b[k] for k in ['mean_B_T','center_Bmag_T','RMS_ppm','weighted_RMS_ppm','residual_RMS_ppm','slope_RMS_ppm','gx_T_per_m','gz_T_per_m','sampled_p2p_mean_ppm']},iterations=o['callback_iterations'],evaluations=o['objective_evaluations'],stop_reason=o['stop_reason'],strict_KKT_passed=o['solver_success'],KKT=b['constrained_KKT'],mean_floor_T=.040,slope_weight=.1,optimization_validation_criticalpath_s=summary['optimization_validation_criticalpath_s'],optimizer_s=o['elapsed_optimizer_s'],validation_criticalpath_s=(max(ends)-min(starts)).total_seconds(),validation_jobs_sum_s=sum(x['external_s'] for x in states.values()),validation_sum_peak_GiB=sum(x['peak_RSS_GiB'] for x in states.values()),validations={k:{name:x[name] for name in ['ndof','mean_B_T','center_Bmag_T','RMS_ppm','weighted_RMS_ppm','residual_RMS_ppm','slope_RMS_ppm','gx_T_per_m','gz_T_per_m','state_solve','validation_wall_s']} for k,x in v.items()},checks=dict(mean_all_pass=True,strength_all_pass=True,FEM_all_pass=True,cold_warm_weighted_ppm=b['weighted_RMS_ppm']-o['best_feasible']['weighted_RMS_ppm'],cold_warm_mean_mT=(b['mean_B_T']-o['best_feasible']['mean_B_T'])*1000),geometry_removed_ids=list(range(35,43)),remaining_inner_count=32,symmetric_pairs=16)
pre=load(F/'reference/prerestoration_validation_base.json')
s['checks'].update(cold_warm_weighted_ppm=pre['weighted_RMS_ppm']-o['best_feasible']['weighted_RMS_ppm'],cold_warm_mean_mT=(pre['mean_B_T']-o['best_feasible']['mean_B_T'])*1000,cold_warm_scope='Original practical checkpoint before feasibility restoration')
s['feasibility_restoration']=load(F/'FEASIBILITY_RESTORATION.json');s['status']='PRACTICAL_CONVERGENCE_PLUS_FEASIBILITY_RESTORATION_INDEPENDENTLY_VALIDATED'
save(F/'FINAL_SUMMARY.json',s)
rows=[]
for line in (F/'results/evaluations.jsonl').read_text().splitlines():
 x=json.loads(line);n=x['state_solve'];nt=n.get('phase_timers',{});g=x.get('sensitivity') or {}
 row=dict(evaluation=x['evaluation'],UTC=x['utc'],total_s=x['total_s'],nonlinear_s=n['wall_s'],sensitivity_s=g.get('total_s',0),residual_assembly_s=nt.get('residual_assembly_norm_s',0),nonlinear_Jacobian_assembly_s=nt.get('Jacobian_assembly_s',0),nonlinear_factorization_s=nt.get('factorization_s',0),nonlinear_linear_solve_s=nt.get('linear_solve_s',0),nonlinear_backtracking_and_roundoff_s=nt.get('line_search_s',0),constant_RHS_assembly_s=g.get('constant_RHS_preparation_s',0),sensitivity_Jacobian_assembly_s=g.get('Jacobian_assembly_s',0),sensitivity_factorization_s=g.get('factorization_s',0),tangent_solve_and_defect_s=sum(g.get('tangent_solve_defect_s',[])),ROI_derivative_s=sum(g.get('ROI_derivative_s',[])))
 rows.append(row)
profile={k:sum(row[k] for row in rows) for k in rows[0] if k.endswith('_s')};profile.update(unique_evaluations=len(rows),cache_hits=o['cache_hits'],optimizer_elapsed_s=o['elapsed_optimizer_s'],optimizer_unattributed_overhead_s=o['elapsed_optimizer_s']-profile['total_s'],factorization_total_s=profile['nonlinear_factorization_s']+profile['sensitivity_factorization_s'],timers_are_nested=True,scope='Measured wall in optimizer process only; nested categories must not be summed with parents; overhead includes telemetry/checkpoint/SLSQP/line-search dispatch')
with (F/'results/timing_phases.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
save(F/'results/timing_profile.json',profile)
g=c['geometry_mm'];mag=c['magnet'];n=32
with (F/'results/final_magnets.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['original_id','x_mm','z_mm','angle_deg_from_right','strength','source_x','source_z'])
 for j,(x,z) in enumerate(g['inner_centers_xz_mm']):w.writerow([g['inner_original_ids_1based'][j],x,z,b['angles_deg'][j],b['strengths'][j],b['full_components_xz'][j],b['full_components_xz'][n+j]])
fig,axs=plt.subplots(2,2,figsize=(11,8),layout='constrained')
hist=load(F/'results/history.json');feasible=[x for x in hist if x['feasible']]
for key,label in [('weighted_RMS_ppm','Weighted RMS'),('residual_RMS_ppm','Residual RMS'),('slope_RMS_ppm','Slope RMS')]:axs[0,0].plot([x['iteration'] for x in feasible],[x[key] for x in feasible],label=label)
axs[0,0].set(xlabel='Iteration (feasible states only)',ylabel='ppm',yscale='log',title='Affine residual + 0.1 x slope variance');axs[0,0].legend(fontsize=8);axs[0,0].grid(alpha=.2)
axs[0,1].plot([x['iteration'] for x in feasible],[x['mean_mT'] for x in feasible]);axs[0,1].axhline(40,color='red',ls='--');axs[0,1].set(xlabel='Iteration',ylabel='Area mean |B| (mT)',title='Hard mean-field constraint')
for ax,kind in zip(axs[1],['initial','final']):
 data=np.load(F/'results'/f'{kind}_ROI_map.npz');m=i if kind=='initial' else b;xx,zz=data['x_mm'],data['z_mm'];bm=np.linalg.norm(data['vectors'],axis=-1);fit=m['affine_fit_at_ROI_center_T']+m['gx_T_per_m']*xx*.001+m['gz_T_per_m']*(zz-60)*.001
 residual=np.where(data['ellipse_mask'],(bm-fit)/m['mean_B_T']*1e6,np.nan)
 im=ax.pcolormesh(xx,zz,residual,shading='auto',cmap='coolwarm');fig.colorbar(im,ax=ax,label='Residual ppm');ax.set(xlabel='x (mm)',ylabel='z (mm)',title=kind.capitalize()+' after full affine fit')
fig.savefig(F/'plots/summary.png',dpi=180);plt.close(fig)
fig,ax=plt.subplots(figsize=(11,5),layout='constrained')
for name,col in [('steel_polygon','#b9c5cd'),('main_left_polygon','#e9b07b'),('main_right_polygon','#e9b07b')]:ax.add_patch(Polygon(g[name],facecolor=col,edgecolor='#364854'))
for j,(x,z) in enumerate(g['inner_centers_xz_mm']):
 ax.add_patch(Polygon([(x-1.5,z-1.5),(x+1.5,z-1.5),(x+1.5,z+1.5),(x-1.5,z+1.5)],facecolor='#d4e4df',edgecolor='black',lw=.4));theta=np.deg2rad(b['angles_deg'][j]);ax.arrow(x,z,2.5*np.cos(theta),2.5*np.sin(theta),head_width=.7,color='#087f8c',length_includes_head=True);ax.text(x,z+2.2,str(g['inner_original_ids_1based'][j]),ha='center',fontsize=6)
ax.add_patch(Ellipse((0,60),10,2,facecolor='none',edgecolor='red'));ax.set(xlim=(-50,50),ylim=(-14,65),aspect='equal',xlabel='x (mm)',ylabel='z (mm)',title='32 inner magnets / outer10 / ROI60; original IDs');fig.savefig(F/'plots/configuration.png',dpi=180);plt.close(fig)
fig,ax=plt.subplots(figsize=(9,3),layout='constrained');ax.barh(list(states),[x['external_s'] for x in states.values()],left=[(t-min(starts)).total_seconds() for t in starts]);ax.invert_yaxis();ax.set(xlabel='Seconds since first validation launch',title='Three independent cold validations, 8 threads each');fig.savefig(F/'plots/validation_concurrency.png',dpi=160);plt.close(fig)
save(F/'results/validation_differences.json',{k:{'mean_delta_mT':(x['mean_B_T']-b['mean_B_T'])*1000,'weighted_RMS_delta_ppm':x['weighted_RMS_ppm']-b['weighted_RMS_ppm'],'residual_RMS_delta_ppm':x['residual_RMS_ppm']-b['residual_RMS_ppm'],'CV_delta_ppm':x['RMS_ppm']-b['RMS_ppm']} for k,x in v.items()})
(F/'README_REPRODUCE.txt').write_text('32 inner magnets (16 symmetric pairs); original31/32 plus35..42 removed to air. Main20x20 magnets outward10deg around original pivots. All physical+x strength1 initial. Fixed full10x2mm ellipse centered(0,60)mm.\nHard per-case mean|B|>=0.040T, strengths0..3. Objective is affine residual variance plus0.1*slope variance divided by actual area mean squared. Full weighted fit gx,gz in T/m. RMS_ppm remains totalCV; weighted_RMS_ppm is sqrt(objective)*1e6. No clipping or mean penalty.\nCopy to a new folder before reproduction. Existing environment /mnt/ngsolve/experiments/ec2_parallel_20261025; PYTHONPATH=install/lib/python3.11/site-packages;LD_LIBRARY_PATH=install/lib:env/lib. OMP/BLAS/MKL/NUMEXPR=1. run_ec2.py --mode validate --case base --threads8 (use --threads 8); refined/expanded separate folders. Optimizer24threads,32 implicit tangents, bounded-polar SLSQP.\nBest feasible state only; practical plateau <0.1% weightedJ improvement over12 iterations after24 iterations with8feasible points, or SLSQP ftol1e-8. Original KKT1e-6 remains diagnostic, not claimed if unmet. Strict FEM residual2e-14 with existing gated5e-14 roundoff ceiling.\nTiming rows are UTC plus JST; total criticalpath not sum of overlapping stages. Agent elapsed includes reasoning/tools/waits and is not CPU or pure coding time. Selected candidate includes one documented angle-only mean-feasibility restoration; optimizer_result retains original practical checkpoint. See FEASIBILITY_RESTORATION.json. No credentials included.\n',encoding='utf8')
print(json.dumps(dict(final=s['final'],optimizer_s=s['optimizer_s'],optimization_validation_s=s['optimization_validation_criticalpath_s'],profile=profile),indent=2))
