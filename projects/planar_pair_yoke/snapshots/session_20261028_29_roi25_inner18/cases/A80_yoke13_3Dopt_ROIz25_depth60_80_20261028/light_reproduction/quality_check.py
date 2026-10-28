from pathlib import Path
import json,sys,numpy as np
R=Path(__file__).resolve().parent;S=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else R/'remote_snapshot';records={}
for depth in [60]:
 D=S/f'depth{depth}';V=D/'final_checks';cfg=json.loads((V/'config/case3d.json').read_text());s=json.loads((V/'output/summary3d.json').read_text())
 m=s['cases']['p4'];selected=json.loads((D/'results/selected_candidate.json').read_text());initial=json.loads((D/'results/initial.json').read_text())
 assert selected['J']<=initial['J'] and cfg['ROI']['center_mm']==[0.,25.] and cfg['mean_field_lower_bound_T'] is None
 assert cfg['layout']['minimum_inner_clearance_mm']>=.5-1e-8
 assert 7-1e-10<=cfg['outer_angle_deg']<=30+1e-10
 assert all(v['nonlinear_residual']<1e-12 for v in s['cases'].values())
 a=np.load(V/'runs/p4/ROI.npz');b=np.linalg.norm(a['B_T'],axis=1);mu=float(a['weights']@b)*1000
 assert abs(mu-m['mean_mT'])<1e-9 and np.isfinite(b).all()
 axis=np.load(V/'output/axis_3d.npz');assert np.allclose(axis['z_mm'],np.linspace(10,40,301))
 center=float(np.linalg.norm(axis['B_T'][150])*1000);assert abs(center-m['center_mT'])<1e-9
 scan=json.loads((V/'output/ROI_height_scan.json').read_text());row=next(v for v in scan['rows'] if v['z_mm']==25)
 assert abs(row['mean_mT']-mu)<1e-9 and abs(row['weighted_RMS_ppm']-m['weighted_RMS_ppm'])<1e-5
 assert all(r['mean_mT'] is None for r in scan['rows'] if not r['ROI_entirely_air_at_quadrature'])
 p=s['cases']['base'];outer=s['cases']['outer']
 records[str(depth)]={'cold_weighted_RMS_difference_ppm':m['weighted_RMS_ppm']-selected['weighted_RMS_ppm'],
  'p4_minus_p3_weighted_RMS_ppm':m['weighted_RMS_ppm']-p['weighted_RMS_ppm'],
  'outer_minus_base_p3_weighted_RMS_ppm':outer['weighted_RMS_ppm']-p['weighted_RMS_ppm'],
  'p4_minus_p3_mean_mT':m['mean_mT']-p['mean_mT'],'outer_minus_base_p3_mean_mT':outer['mean_mT']-p['mean_mT'],
  'mean_ratio_final_initial':mu/initial['mean_mT'],'original_nonlinear_target_passed':True,
  'axis_center_matches_ROI_result':True,'scan25_matches_fixed_ROI':True,
  'material_intersecting_scan_heights':[r['z_mm'] for r in scan['rows'] if not r['ROI_entirely_air_at_quadrature']],
  'gradient_step_comparison':s['gradient_step_comparison']}
stopped=json.loads((S/'depth80/results/user_stopped.json').read_text());assert stopped['status']=='USER_STOPPED_OPTIONAL_DEPTH80'
result={'passed':True,'records':records,'depth80':'User-stopped; no final independent validation. Preserved state only.','scope':'Depth60 saved-data consistency and nonlinear targets. Discretization/boundary differences are reported, not silently treated as zero. No strictKKT/global optimum certification.'}
(R/'output/numerical_QA.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
