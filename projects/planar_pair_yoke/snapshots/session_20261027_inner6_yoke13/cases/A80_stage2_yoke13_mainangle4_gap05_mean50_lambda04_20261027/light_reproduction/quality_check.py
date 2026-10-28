from pathlib import Path
import json,numpy as np
R=Path(__file__).resolve().parent
v=json.loads((R/'output/field2d_summary.json').read_text());out={}
out['2D_validation']={}
for n,m in v['independent_validation'].items():
 assert m['mean_B_T']>=.05 and m['mean_feasible']
 state=m['state'];assert state['strict_residual_target_met'] or state['roundoff_limited_accepted']
 assert state['final_relative_residual']<=5e-14
 out['2D_validation'][n]={k:state[k] for k in state if any(s in k for s in ['residual','roundoff','strict'])}
 out['2D_validation'][n]['mean_mT']=m['mean_B_T']*1000
 assert abs(m['RMS_ppm']**2-m['residual_RMS_ppm']**2-m['slope_RMS_ppm']**2)<.1
g=v['metrics']['geometry_guard'];assert g['outer_remaining_thickness_mm']>=3-1e-10 and g['whole_width_mm']<=90+1e-10
assert v['layout']['minimum_inner_clearance_mm']>=.5
out['geometry_guard']=g
previous=json.loads((R/'source/field2d_summary.json').read_text())['metrics'];current=v['metrics']
keys=['mean_B_T','center_Bmag_T','residual_RMS_ppm','slope_RMS_ppm','RMS_ppm','weighted_RMS_ppm','gx_T_per_m','gz_T_per_m','outer_angle_deg']
out['previous_11mm_vs_current_13mm']={'previous':{k:previous[k] for k in keys},'current':{k:current[k] for k in keys},'note':'Thickness and allowable main angle change together; this comparison does not isolate their individual effects. Same lambda=.4.'}
configs=[]
for d in [60,80]:
 V=R/f'verification3d_{d}';m=json.loads((V/'output/summary3d.json').read_text())['cases']['p4'];a=np.load(V/'output/axis_3d.npz');z=a['z_mm'];b=np.linalg.norm(a['B_T'],axis=1)*1000;i=int(np.argmin(abs(z-35)));roi=(z>=33.5)&(z<=36.5);grad=a['derivatives_T_m']
 error=abs(b[i]-m['center_mT']);assert error<1e-8
 assert abs(m['total_RMS_ppm']**2-m['residual_RMS_ppm']**2-m['slope_RMS_ppm']**2)<.1
 out[str(d)]={'axis_center_mT':float(b[i]),'center_agreement_mT':float(error),'axis_local_center_dBdz_T_m':float(grad[2,i]),'ROI_fit_gz_T_m':m['gz_T_m'],'ROI_h05_vs_h1_max_T_m':float(abs(grad[1,roi]-grad[2,roi]).max()),'variance_identity_error_ppm2':float(abs(m['total_RMS_ppm']**2-m['residual_RMS_ppm']**2-m['slope_RMS_ppm']**2))}
 p=R/'remote_snapshot'/f'verification3d_{d}/config/case3d.json'
 if p.exists():
  c=json.loads(p.read_text());assert c.pop('depth_mm')==d;configs.append(c)
if configs:assert len(configs)==2 and configs[0]==configs[1]
(R/'output/numerical_QA.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
