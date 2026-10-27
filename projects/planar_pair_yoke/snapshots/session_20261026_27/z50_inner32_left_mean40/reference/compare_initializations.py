"""Compare saved, finalized results only; no finite-element computation."""
from pathlib import Path
import json,csv,hashlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parent; F=R/'final_inner32_z50_leftinit'; RF=F/'reference/right_start'
def load(p):return json.loads(p.read_text(encoding='utf8'))
def save(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False)+'\n',encoding='utf8')
lc=load(F/'config/case.json');rc=load(RF/'config/case.json')
assert lc['ROI']==rc['ROI'] and lc['geometry_mm']==rc['geometry_mm'] and lc['magnet']==rc['magnet']
for k in ['steel','numerics','symmetry','strengths','per_case_constraints']:assert lc[k]==rc[k],k
for n,h in load(F/'reference/RIGHT_START_REFERENCE_SHA256.json').items():assert hashlib.sha256((RF/n).read_bytes()).hexdigest()==h,n
lo=load(F/'results/optimizer_result.json');ro=load(RF/'results/optimizer_result.json')
lh=load(F/'results/history.json');rh=load(RF/'results/history.json')
lf=load(F/'results/validation_base.json');rf=load(RF/'results/validation_base.json')
lb=load(F/'reference/left_raw_optimizer_best_validation.json');rb=load(RF/'raw_optimizer_best/validation_base.json')
metric_names=['weighted_RMS_ppm','residual_RMS_ppm','slope_RMS_ppm','RMS_ppm','mean_B_T','center_Bmag_T','gx_T_per_m','gz_T_per_m','sampled_p2p_mean_ppm']
def metrics(v):
 d={k:v[k] for k in metric_names if k in v};d['mean_margin_mT']=(v['mean_B_T']-.040)*1000
 d['strength_min']=float(min(v['pair_strengths']));d['strength_max']=float(max(v['pair_strengths']))
 d['strength_pairs_at_upper_1e6']=int(np.sum(np.array(v['pair_strengths'])>=3-1e-6));d['strength_pairs_at_zero_1e6']=int(np.sum(np.array(v['pair_strengths'])<=1e-6))
 d['center_Bx_Bz_T']=v['center_Bx_Bz_T'];d['center_angle_deg']=float(np.degrees(np.arctan2(v['center_Bx_Bz_T'][1],v['center_Bx_Bz_T'][0])))
 if 'steel' in v:d['steel_above_table_sample_fraction']=v['steel']['fraction_samples_above_table_endpoint']
 if 'strict_active_set_KKT' in v:d['strict_active_set_KKT']={k:v['strict_active_set_KKT'][k] for k in ['constraint_active_for_KKT','lambda_estimated','projected_Lagrangian_gradient_inf','complementarity_abs']}
 return d
def design(a,b,label):
 a=np.array(a);b=np.array(b);assert a.shape==b.shape==(32,)
 aa=np.column_stack((a[:16],a[16:]));bb=np.column_stack((b[:16],b[16:]));sa=np.linalg.norm(aa,axis=1);sb=np.linalg.norm(bb,axis=1)
 ta=np.arctan2(aa[:,1],aa[:,0]);tb=np.arctan2(bb[:,1],bb[:,0]);dt=np.degrees(np.arctan2(np.sin(tb-ta),np.cos(tb-ta)))
 meaningful=(sa>1e-6)&(sb>1e-6)
 with (F/f'comparison_parameters_{label}.csv').open('w',newline='',encoding='utf8') as f:
  w=csv.writer(f);w.writerow(['pair_index','original_left_id','original_right_id','right_start_Mx','right_start_Mz','left_start_Mx','left_start_Mz','delta_Mx','delta_Mz','right_start_strength','left_start_strength','right_start_angle_deg','left_start_angle_deg','wrapped_delta_angle_deg','angle_meaningful'])
  for j in range(16):
   pair=lc['symmetry']['pairs'][j];w.writerow([j+1,pair['original_left_id_1based'],pair['original_right_id_1based'],*aa[j],*bb[j],*(bb[j]-aa[j]),sa[j],sb[j],np.degrees(ta[j]),np.degrees(tb[j]),dt[j] if meaningful[j] else '',bool(meaningful[j])])
 return dict(max_component_difference=float(np.max(np.abs(b-a))),RMS_component_difference=float(np.sqrt(np.mean((b-a)**2))),max_pair_vector_difference=float(np.max(np.linalg.norm(bb-aa,axis=1))),max_strength_difference=float(np.max(abs(sb-sa))),max_meaningful_angle_difference_deg=float(np.max(abs(dt[meaningful]))) if np.any(meaningful) else None,near_zero_angle_threshold=1e-6,meaningful_angle_pairs=int(meaningful.sum()),same_to_component_tolerance_1e8=bool(np.max(abs(b-a))<=1e-8))
def field(pa,pb,mean_a_T,mean_b_T):
 a=np.load(pa);b=np.load(pb)
 for k in ['x_mm','z_mm','ellipse_mask']:assert np.array_equal(a[k],b[k]),k
 mask=a['ellipse_mask'];av=a['vectors'][mask];bv=b['vectors'][mask];assert np.all(np.isfinite(av)) and np.all(np.isfinite(bv))
 am=np.linalg.norm(av,axis=1);bm=np.linalg.norm(bv,axis=1);dv=np.linalg.norm(bv-av,axis=1);dm=bm-am
 ang=np.degrees(np.arctan2(av[:,0]*bv[:,1]-av[:,1]*bv[:,0],np.sum(av*bv,axis=1)))
 dn=(bm/mean_b_T-am/mean_a_T)*1e6
 return dict(samples=int(mask.sum()),normalization_area_mean_T=[mean_a_T,mean_b_T],sampling='Unweighted same401x161 rectangular display grid restricted to ellipse; NOT the objective Gauss area quadrature',vector_difference_RMS_uT=float(np.sqrt(np.mean(dv**2))*1e6),vector_difference_max_uT=float(np.max(dv)*1e6),magnitude_difference_RMS_uT=float(np.sqrt(np.mean(dm**2))*1e6),magnitude_difference_max_uT=float(np.max(abs(dm))*1e6),normalized_magnitude_difference_RMS_ppm=float(np.sqrt(np.mean(dn**2))),normalized_magnitude_difference_max_ppm=float(np.max(abs(dn))),orientation_difference_RMS_deg=float(np.sqrt(np.mean(ang**2))),orientation_difference_max_deg=float(np.max(abs(ang))),global_reversal_vector_sum_RMS_uT=float(np.sqrt(np.mean(np.sum((bv+av)**2,axis=1)))*1e6))
assert lf['mesh_sha256']==rf['mesh_sha256']==lb['mesh_sha256']==rb['mesh_sha256']
stages={}
for name,a,b,ap,bp in [('raw_best_before_restoration',rb,lb,RF/'raw_optimizer_best/final_ROI_map.npz',F/'reference/left_raw_optimizer_best_ROI_map.npz'),('adopted_final',rf,lf,RF/'results/final_ROI_map.npz',F/'results/final_ROI_map.npz')]:
 stages[name]=dict(right=metrics(a),left=metrics(b),design=design(a['parameters'],b['parameters'],name),field=field(ap,bp,a['mean_B_T'],b['mean_B_T']),mesh_sha256=a['mesh_sha256'])
term=dict(right_iteration=rh[-1]['iteration'],left_iteration=lh[-1]['iteration'],right_feasible=rh[-1]['feasible'],left_feasible=lh[-1]['feasible'],right_terminal_minus_best_max_component=float(np.max(abs(np.array(rh[-1]['parameters'])-ro['best_parameters']))),left_terminal_minus_best_max_component=float(np.max(abs(np.array(lh[-1]['parameters'])-lo['best_parameters']))),design=design(rh[-1]['parameters'],lh[-1]['parameters'],'last_completed_callback'),note='Raw field comparison is for best feasible optimizer candidate; last callback designs are reported separately when different. No uncomputed terminal field is inferred.')
unc={}
for label,root in [('right',RF),('left',F)]:
 base=load(root/'results/validation_base.json');unc[label]={}
 for c in ['refined','expanded']:
  v=load(root/'results'/f'validation_{c}.json');other=load((RF if root==F else F)/'results'/f'validation_{c}.json');assert v['mesh_sha256']==other['mesh_sha256']
  unc[label][c]=dict(metrics=metrics(v),mean_difference_mT=(v['mean_B_T']-base['mean_B_T'])*1000,weighted_RMS_difference_ppm=v['weighted_RMS_ppm']-base['weighted_RMS_ppm'],field=field(root/'results/final_ROI_map.npz',root/'results'/f'final_ROI_map_{c}.npz',base['mean_B_T'],v['mean_B_T']))
summary=dict(only_change='All32 actual inner initial vectors right+x1 to left-x1; main magnets unchanged',same_geometry_materials_ROI_quadrature_meshes=True,initial={'right':metrics(ro['initial']),'left':metrics(lo['initial'])},stages=stages,last_completed_callbacks=term,cross_mesh_uncertainty=unc,termination={'right':{k:ro[k] for k in ['stop_reason','solver_success','callback_iterations','objective_evaluations','practical_termination']},'left':{k:lo[k] for k in ['stop_reason','solver_success','callback_iterations','objective_evaluations','practical_termination']}},restoration={'right':load(RF/'FINAL_SUMMARY.json').get('feasibility_restoration'),'left':load(F/'FINAL_SUMMARY.json').get('feasibility_restoration')},interpretation_limit='Two starts with practical termination do not establish global optimality or strict convergence. Numerical design identity and physical field equivalence are separate questions; inspect raw and restored stages independently.')
summary['observed_uncertainty_max_vector_RMS_uT']=max(v['field']['vector_difference_RMS_uT'] for side in unc.values() for v in side.values())
summary['observed_uncertainty_max_magnitude_RMS_uT']=max(v['field']['magnitude_difference_RMS_uT'] for side in unc.values() for v in side.values())
save(F/'INITIALIZATION_COMPARISON.json',summary)

with (F/'comparison_metrics.csv').open('w',newline='',encoding='utf8') as f:
 w=csv.writer(f);w.writerow(['stage','metric','right_start','left_start','left_minus_right'])
 for stage,vals in [('initial',summary['initial'])]+[(n,v) for n,v in stages.items()]:
  for k in metric_names:
   if k in vals['right'] and k in vals['left']:w.writerow([stage,k,vals['right'][k],vals['left'][k],vals['left'][k]-vals['right'][k]])
fig,axs=plt.subplots(2,2,figsize=(11,7.3),layout='constrained')
for h,label in [(rh,'Right initial'),(lh,'Left initial')]:
 good=[x for x in h if x['feasible']];axs[0,0].plot([x['iteration'] for x in good],[x['weighted_RMS_ppm'] for x in good],label=label);axs[0,1].plot([x['iteration'] for x in good],[x['mean_mT'] for x in good],label=label)
axs[0,0].set(xlabel='Iteration (feasible only)',ylabel='Weighted RMS (ppm)');axs[0,0].legend();axs[0,1].set(xlabel='Iteration (feasible only)',ylabel='Mean |B| (mT)');axs[0,1].axhline(40,ls='--',color='gray')
for a,b,label in [(rb,lb,'Raw best'),(rf,lf,'Adopted final')]:
 d=np.array(b['parameters'])-a['parameters'];axs[1,0].plot(np.arange(1,17),np.hypot(d[:16],d[16:]),marker='.',label=label)
axs[1,0].set(xlabel='Symmetric pair index',ylabel='Cartesian source vector difference');axs[1,0].legend()
a=np.load(RF/'results/final_ROI_map.npz');b=np.load(F/'results/final_ROI_map.npz');dm=(np.linalg.norm(b['vectors'],axis=-1)-np.linalg.norm(a['vectors'],axis=-1))*1e6
im=axs[1,1].pcolormesh(a['x_mm'],a['z_mm'],np.where(a['ellipse_mask'],dm,np.nan),shading='auto',cmap='coolwarm');fig.colorbar(im,ax=axs[1,1],label='Left - Right |B| (uT)');axs[1,1].set(xlabel='x (mm)',ylabel='z (mm)',title='Adopted fields, same grid')
fig.savefig(F/'plots/initialization_comparison.png',dpi=180);plt.close(fig)
print(json.dumps({'stages':stages,'last_completed_callbacks':term,'cross_mesh_uncertainty':unc},indent=2))
