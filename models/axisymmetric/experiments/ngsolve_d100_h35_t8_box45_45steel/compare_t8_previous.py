"""Explicit comparison across TWO geometry/search conditions, not a pure optimizer delta."""
from pathlib import Path
import json,csv,hashlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import axisym as a
from shape_adjoint import face_map
from study_d100 import T,BOX,R,H

def build_comparison(summary,coefficients):
    old=json.loads((a.BASE/'fixtures/previous_T5_summary.json').read_text());oldT=old['conditions']['initial_pole_thickness_mm']
    profile=np.genfromtxt(a.BASE/'fixtures/previous_T5_profile.csv',delimiter=',',names=True);u,M=face_map();front=M@coefficients;out=a.BASE/'deliverables';rows=[]
    fig,axs=plt.subplots(1,2,figsize=(13,5.5),layout='constrained')
    axs[0].plot(profile['r_mm'],profile['front_z_mm'],color='#c37a21',label='Previous: T5, coefficients +/-3 mm');axs[0].plot(R*u,front,'o-',ms=2,color='#276d9b',label='New: T8, coefficients +/-4.5 mm');axs[0].axhline(0,color='.55',ls=':',label='Initial flat front, both cases')
    axs[0].axhline(-oldT,color='#c37a21',ls='--',alpha=.7,label=f'Previous back z={-oldT:g}');axs[0].axhline(-T,color='#276d9b',ls='--',alpha=.7,label=f'New back z={-T:g}');axs[0].set(xlabel='Radius r (mm)',ylabel='Front / back z (mm)',title='Same front reference z=0 and fixed ROI H=35 mm');axs[0].legend(fontsize=8,loc='lower left')
    axs[1].plot(profile['r_mm'],profile['thickness_mm'],color='#c37a21',label='Previous optimized thickness');axs[1].plot(R*u,T+front,'o-',ms=2,color='#276d9b',label='New optimized thickness');axs[1].axhline(oldT,color='#c37a21',ls=':',label=f'Previous initial thickness {oldT:g} mm');axs[1].axhline(T,color='#276d9b',ls=':',label=f'New initial thickness {T:g} mm');axs[1].set(xlabel='Radius r (mm)',ylabel='Actual pole thickness (mm)',title='Thickness is measured from each case\'s back');axs[1].legend(fontsize=8,loc='best')
    for ax in axs:ax.grid(alpha=.2)
    fig.suptitle('Geometry changed: pole back and 10 mm magnet move rearward by 3 mm',fontsize=13)
    figure='profile_comparison_D100_H35_T8.png';fig.savefig(out/figure,dpi=180);plt.close(fig)
    if summary is None:return {'figure':figure,'min_thickness_mm':float((T+front).min()),'max_thickness_mm':float((T+front).max()),'center_thickness_mm':float(T+front[0]),'outer_thickness_mm':float(T+front[-1])}
    for label,d,thickness,box in [('previous_T5',old,oldT,3.),('new_T8',summary,T,BOX)]:
        for comp in d['comparison']:
            rows.append({'case':label,'material':comp['material'],'initial_thickness_mm':thickness,'back_z_mm':-thickness,'magnet_bottom_z_mm':-thickness-10,'coefficient_half_range_mm':box,'H_mm':H,'rms_ppm':comp['candidate_rms_ppm'],'center_T':comp['candidate_center_T'],'gradient_T_m':comp['candidate_gradient_T_m'],'min_thickness_mm':d['min_thickness_mm'],'max_thickness_mm':d['max_thickness_mm'],'active_bound_count':d['box_stationarity']['active_bound_count']})
    with (out/'previous_vs_T8_comparison.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    point_changes=[]
    for mat,index in [('sensors2024',4),('ma2015',7)]:
        before=np.load(a.BASE/'fixtures'/f'previous_T5_{mat}_field192.npz');after=np.load(a.BASE/'results'/f'D100_H35_T8_{index:02d}_{mat}_candidate'/'field_192.npz')
        for key in ['r_mm','z_mm','weight_mm3']:np.testing.assert_array_equal(before[key],after[key])
        weights=after['weight_mm3']/after['weight_mm3'].sum()
        point_changes.append({'material':mat,'identical_physical_points_and_weights':True,'weighted_RMS_difference':{key:float(np.sqrt(weights@((after[key]-before[key])**2))) for key in ['Br_T','Bz_T','Bmag_T','residual_ppm']},'note':'Both geometry and search bounds changed; residuals each use their own center normalization.'})
    hashes=json.loads((a.BASE/'fixtures/previous_project_hashes.json').read_text());checks=[]
    for row in hashes:
        p=Path(row['path']);exists=p.is_file();same=hashlib.sha256(p.read_bytes()).hexdigest()==row['sha256'] if exists else None
        if same is False:raise AssertionError('Previous project file changed: '+str(p))
        checks.append({'path':str(p),'present_on_this_host':exists,'unchanged':same})
    (a.BASE/'verification/previous_project_preserved.json').write_text(json.dumps(checks,indent=2))
    return {'figure':figure,'rows':rows,'center_thickness_mm':float(T+front[0]),'outer_thickness_mm':float(T+front[-1]),'same_physical_points_comparison':point_changes,'geometry_change':'Front z=0 and ROI z=35 are fixed. Initial pole thickness5->8; back-5->-8; magnet[-15,-5]->[-18,-8]. Search box3->4.5mm. Two changed factors; not an isolated optimizer-only comparison.','old_optimization_wall_s':old['optimization_wall_s'],'new_optimization_wall_s':summary['optimization_wall_s']}
