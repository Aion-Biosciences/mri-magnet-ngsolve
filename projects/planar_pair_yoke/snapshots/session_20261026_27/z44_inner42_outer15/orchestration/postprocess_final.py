from pathlib import Path
import json,csv,datetime
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parent;F=R/'final_2d_z44';raw=R/'returned'
def load(p):return json.loads(p.read_text())
opt=load(F/'results/optimizer_result.json');vals={c:load(F/'results'/('validation_'+c+'.json')) for c in ['base','refined','expanded']};b=vals['base'];bench=load(F/'benchmark_results.json');init=load(F/'results/initial_metrics.json')
states={c:load(raw/'job_states'/('validation_'+c+'.json')) for c in vals}
ends=[datetime.datetime.fromisoformat(s['UTC']) for s in states.values()];starts=[t-datetime.timedelta(seconds=s['external_s']) for t,s in zip(ends,states.values())]
elapsed=(max(ends)-min(starts)).total_seconds()
checks={'optimizer_success':opt['solver_success'],'projected_gradient_passed':opt['projected_polar_gradient_inf_scaled']<=opt['gtol_scaled'],'independent_cold_projected_gradient_passed':b['objective_stationarity_diagnostic']['projected_polar_gradient_inf_scaled']<=opt['gtol_scaled'],'cold_warm_CV_difference_ppm':b['RMS_ppm']-opt['best_feasible']['RMS_ppm'],'cold_warm_mean_difference_mT':1000*(b['mean_B_T']-opt['best_feasible']['mean_B_T']),'all_nonlinear_residuals_passed':all(v['state_solve']['final_relative_residual']<=2e-14 for v in vals.values()),'strength_feasibility_passed':all(v['strength_constraints_passed'] for v in vals.values()),'all_benchmark_numerical_equivalence_passed':all(v['numerical_equivalence_passed'] for v in bench)}
assert all(checks[k] for k in checks if k.endswith('passed') or k=='optimizer_success')
summary={'UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'CONVERGED_AND_INDEPENDENTLY_VALIDATED','instance':'[EC2_INSTANCE_REDACTED]','region':'ap-northeast-1','CV_ppm':b['RMS_ppm'],'mean_mT':b['mean_B_T']*1000,'center_mT':b['center_Bmag_T']*1000,'initial_CV_ppm':init['RMS_ppm'],'initial_mean_mT':init['mean_B_T']*1000,'CV_reduction_percent':100*(1-b['RMS_ppm']/init['RMS_ppm']),'mean_reduction_percent':100*(1-b['mean_B_T']/init['mean_B_T']),'EC2_iterations':opt['continuation_callback_iterations'],'EC2_evaluations':opt['continuation_objective_evaluations'],'EC2_optimizer_seconds':opt['elapsed_continuation_s'],'cumulative_iterations':opt['callback_iterations'],'cumulative_evaluations':opt['objective_evaluations'],'cold_projected_gradient':b['objective_stationarity_diagnostic']['projected_polar_gradient_inf_scaled'],'gtol':opt['gtol_scaled'],'checks':checks,'benchmarks':bench,'independent_validation_concurrency':{'processes':3,'NGSolve_threads_each':8,'BLAS_threads_each':1,'CPUs':['0-7','24-31','8-15'],'actual_elapsed_seconds':elapsed,'first_started_UTC':min(starts).isoformat(),'last_completed_UTC':max(ends).isoformat(),'sum_of_individual_job_elapsed_seconds':sum(s['external_s'] for s in states.values()),'sum_peak_RSS_GiB_upper_bound':sum(s['peak_RSS_GiB'] for s in states.values()),'note':'Observed overlapping execution. Sum of job times is not a separately measured serial baseline.'},'validations':[{ 'case':c,'ndof':v['ndof'],'CV_ppm':v['RMS_ppm'],'mean_mT':1000*v['mean_B_T'],'center_mT':1000*v['center_Bmag_T'],'delta_CV_ppm':v['RMS_ppm']-b['RMS_ppm'],'delta_mean_percent':100*(v['mean_B_T']/b['mean_B_T']-1),'nonlinear_relative_residual':v['state_solve']['final_relative_residual'],'cold_forward_seconds':v['state_solve']['wall_s'],'external_total_seconds':states[c]['external_s'],'peak_RSS_GiB':states[c]['peak_RSS_GiB']} for c,v in vals.items()],'limitations':['Fixed 2D infinite-depth model; no 3D claim or global optimality claim.','All 21 strength variables at upper bound 3; virtual source scaling is not a manufactured N40 grade.','No mean-field floor; CV reduction trades against mean field.','B-H extrapolation unchanged: 29.88% of sampled steel points above 1.91 T, not area fraction.','Base-mesh local convergence verified; refined and boundary cases are evaluations, not re-optimizations.','Finite difference agreement is inherited local directional test, not new all-coordinate FD at final point.'],'shutdown':'Not executed; parent coordinates after completed backup and no-other-jobs check.'}
(F/'FINAL_SUMMARY.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
with (F/'results/thread_timings.csv').open('w',newline='',encoding='utf8') as f:
 keys=['threads','setup_forward_gradient_s','external_s','speedup_vs_T1','peak_RSS_GiB','numerical_equivalence_passed'];w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows({k:r[k] for k in keys} for r in bench)
phase=[]
for n in [1,2,4,8]:
 d=load(next((raw/'runs'/('check_t'+str(n))/'results').glob('start_check*.json')));e=d['evaluation_record'];s=e['sensitivity']
 phase.append({'threads':n,'scope':'same already-converged warm state, setup + forward + 42 source tangents','mesh_generation_s':0,'elapsed_setup_forward_gradient_s':d['elapsed_setup_forward_gradient_s'],'warm_forward_s':e['state_solve']['wall_s'],'Newton_updates':e['state_solve']['Newton_updates'],'sensitivity_total_s':s['total_s'],'constant_RHS_preparation_s':s['constant_RHS_preparation_s'],'Jacobian_assembly_s':s['Jacobian_assembly_s'],'factorization_s':s['factorization_s'],'tangent_solve_and_ROI_s':sum(s['tangent_rhs_solve_ROI_s']),'note':'Tangent solve and ROI are combined by existing timer; no fabricated split. External process time separately recorded.'})
(F/'results/timing_phases.json').write_text(json.dumps(phase,indent=2))
fig,axs=plt.subplots(1,2,figsize=(10,3.5),layout='constrained');ts=[r['threads'] for r in bench];seconds=[r['setup_forward_gradient_s'] for r in bench]
bars=axs[0].bar(range(4),seconds,color=['#71859b']*3+['#087f8c']);axs[0].set(xticks=range(4),xticklabels=ts,xlabel='NGSolve threads; BLAS = 1',ylabel='Wall time (s)',title='Same warm state + 42 tangent RHS')
axs[0].bar_label(bars,fmt='%.2f s',padding=3);axs[0].set_ylim(0,41)
times=[states[c]['external_s'] for c in vals];starts_s=[(t-min(starts)).total_seconds() for t in starts]
axs[1].barh(list(vals),times,left=starts_s,color=['#087f8c','#da9945','#557ab5']);axs[1].invert_yaxis();axs[1].set(xlabel='Seconds since first validation launch',title=f'Three independent 8-thread jobs: {elapsed:.1f} s')
for ax in axs:ax.grid(axis='x' if ax==axs[1] else 'y',alpha=.2)
fig.savefig(F/'plots/performance_and_concurrency.png',dpi=180);plt.close(fig)
# Add fixed main magnets as an explicit separate parameter table.
c=load(F/'config/case.json')
with (F/'results/fixed_main_magnets.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.writer(f);w.writerow(['name','body_angle_deg','magnetization_angle_deg','strength','polygon_vertices_mm'])
 for i,name in enumerate(['left','right']):w.writerow(['mag_'+name,c['geometry_mm']['main_rotation_deg'][i],c['magnet']['main_magnetization_angles_deg'][i],1,json.dumps(c['geometry_mm']['main_'+name+'_polygon'])])
print(json.dumps({k:summary[k] for k in ['status','CV_reduction_percent','mean_reduction_percent','independent_validation_concurrency','checks']},indent=2))
