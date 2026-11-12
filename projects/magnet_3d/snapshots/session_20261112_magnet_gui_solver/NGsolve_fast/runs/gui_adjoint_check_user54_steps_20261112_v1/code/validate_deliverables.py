"""Consistency checks of saved final fields, metrics, geometry and figure inputs."""
from pathlib import Path
import json,datetime
import numpy as np
from air_roi import interfering_materials
R=Path(__file__).resolve().parents[1];O=R/'output'
v=json.loads((R/'results/final_validation.json').read_text(encoding='utf8'));m=json.loads((O/'final_metrics.json').read_text(encoding='utf8'));c=json.loads((O/'final_config.json').read_text(encoding='utf8'))
assert v['all_mean_constraints_passed'] and m['mean_mT']>=28
assert len(c['magnets'])==20 and len(c['layout']['solids'])==21
for check in v['independent_checks'].values():
 assert check['angles10_rad']==c['angles10_rad']
 assert check['mean_mT']>=28 and check['nonlinear_residual']<1e-12
 assert check['minimum_gap_mm']>=.5-1e-10
assert c['geometry_guard']['outer_remaining_thickness_mm']>=3
a=np.genfromtxt(O/'final_axis.csv',delimiter=',',names=True);s=np.genfromtxt(O/'final_ROI_height_scan.csv',delimiter=',',names=True)
center=a[np.argmin(abs(a['z_mm']-35))];scan=s[np.argmin(abs(s['ROI_center_z_mm']-35))]
assert abs(center['Bnorm_mT']-m['center_mT'])<1e-8
for k in ['mean_mT','residual_RMS_ppm','total_RMS_ppm','weighted_RMS_ppm']:assert abs(scan[k]-m[k])<1e-7
assert len(s)==31 and np.array_equal(s['ROI_center_z_mm'],np.arange(20,51))
for row in s:
 hit=interfering_materials(c,row['ROI_center_z_mm'])
 assert bool(row['valid_air_ROI'])==(not bool(hit))
 assert np.isnan(row['mean_mT']) if hit else np.isfinite(row['mean_mT'])
d=a['dBnorm_dz_h005_T_m']-a['dBnorm_dz_h010_T_m'];roi=abs(a['z_mm']-35)<=1.5
out=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),same_final_angles_all_three_checks=True,solids=21,magnets=20,axis_center_difference_mT=float(center['Bnorm_mT']-m['center_mT']),height_scan_z35_matches_final_metrics=True,scan_air_status_checked=True,axis_derivative_h005_h010_max_T_m=float(abs(d).max()),ROI_nearby_axis_derivative_h005_h010_max_T_m=float(abs(d[roi]).max()),center_axis_derivative_T_m=float(center['dBnorm_dz_h010_T_m']),ROI_affine_gz_T_m=m['gz_T_m'],figure_visual_review='Pending actual image inspection; separate review record required',strict_KKT_certified=False)
(R/'validation/deliverable_consistency.json').write_text(json.dumps(out,indent=2),encoding='utf8');print(json.dumps(out,indent=2))
