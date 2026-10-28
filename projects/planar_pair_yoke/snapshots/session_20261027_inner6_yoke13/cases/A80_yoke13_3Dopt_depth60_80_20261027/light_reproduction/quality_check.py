from pathlib import Path
import json,math
import numpy as np
R=Path(__file__).resolve().parent;report={}
for depth in [60,80]:
 V=R/f'depth{depth}/final_checks';s=json.loads((V/'output/summary3d.json').read_text());m=s['cases']['p4']
 c=json.loads((R/f'depth{depth}/results/selected_candidate.json').read_text());i=json.loads((R/f'depth{depth}/results/initial.json').read_text())
 assert c['J']<=i['J'];assert all(r['nonlinear_residual']<1e-12 for r in s['cases'].values())
 assert abs(m['weighted_RMS_ppm']-c['weighted_RMS_ppm'])<.001,'Cold field does not reproduce'
 assert abs(m['mean_mT']-c['mean_mT'])<1e-6
 a=np.load(V/'output/axis_3d.npz');ix=np.argmin(abs(a['z_mm']-35));assert abs(a['z_mm'][ix]-35)<1e-10
 assert abs(np.linalg.norm(a['B_T'][ix])*1000-m['center_mT'])<1e-6
 scan=json.loads((V/'output/ROI_height_scan.json').read_text());row=next(r for r in scan['rows'] if r['z_mm']==35)
 assert abs(row['mean_mT']-m['mean_mT'])<1e-6
 assert abs(row['residual_RMS_ppm']-m['residual_RMS_ppm'])<.001
 assert abs(m['total_RMS_ppm']**2-m['residual_RMS_ppm']**2-m['slope_RMS_ppm']**2)<.01
 band=(a['z_mm']>=33.5)&(a['z_mm']<=36.5);d=a['derivatives_T_m']
 report[depth]={'cold_weighted_RMS_difference_ppm':m['weighted_RMS_ppm']-c['weighted_RMS_ppm'],'mean_change_pct':100*(m['mean_mT']/i['mean_mT']-1),'weighted_RMS_improvement_pct':100*(1-m['weighted_RMS_ppm']/i['weighted_RMS_ppm']),'ROI_band_h05_vs_h1_max_T_m':float(abs(d[1,band]-d[2,band]).max()),'full_axis_h05_vs_h1_max_T_m':float(abs(d[1]-d[2]).max()),'p4_minus_p3_weighted_RMS_ppm':m['weighted_RMS_ppm']-s['cases']['base']['weighted_RMS_ppm'],'outer_minus_base_weighted_RMS_ppm':s['cases']['outer']['weighted_RMS_ppm']-s['cases']['base']['weighted_RMS_ppm'],'mean_floor_not_required':True}
(R/'output/numerical_QA.json').write_text(json.dumps({'passed':True,'checks':report,'note':'Passed consistency checks do not erase mesh/boundary uncertainty; no strictKKT or globaloptimum claim.'},indent=2))
print(json.dumps(report,indent=2))
