"""H30 to H25: same physical baseline and bounds, shifted fixed ROI."""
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
    old=json.loads((a.BASE/'fixtures/previous_H30_summary.json').read_text())
    profile=np.genfromtxt(a.BASE/'fixtures/previous_H30_profile.csv',delimiter=',',names=True)
    u,M=face_map();front=M@coefficients;out=a.BASE/'deliverables';rows=[]
    fig,axs=plt.subplots(1,2,figsize=(13,5.4),layout='constrained')
    axs[0].plot(profile['r_mm'],profile['front_z_mm'],color='#b27328',label='Optimized for H30')
    axs[0].plot(R*u,front,'o-',ms=2,color='#236a9c',label='Optimized for H25')
    axs[0].axhline(0,color='.55',ls=':',label='Initial flat front z=0')
    axs[0].axhline(-T,color='.25',ls='--',label='Fixed back z=-8 mm')
    axs[0].set(xlabel='Radius r (mm)',ylabel='Front / back z (mm)',title='D100, T8, 10 coefficients in +/-4.5 mm')
    axs[0].legend(fontsize=9,loc='lower left')
    axs[1].plot(profile['r_mm'],profile['thickness_mm'],color='#b27328',label='Optimized for H30')
    axs[1].plot(R*u,T+front,'o-',ms=2,color='#236a9c',label='Optimized for H25')
    axs[1].axhline(T,color='.5',ls=':',label='Flat 8 mm start, both runs')
    axs[1].set(xlabel='Radius r (mm)',ylabel='Actual pole thickness (mm)',title='Common back and magnet coordinates')
    axs[1].legend(fontsize=9,loc='best')
    for ax in axs:ax.grid(alpha=.2)
    fig.suptitle('Only target ROI height changed: H30 -> H25; magnet z=-18 to -8 mm')
    figure='profile_comparison_D100_H25_T8.png';fig.savefig(out/figure,dpi=180);plt.close(fig)
    for label,d,height in [('optimized_H30_at_H30',old,30),('optimized_H25_at_H25',summary,25)]:
        for comp in d['comparison']:
            rows.append({'case':label,'material':comp['material'],'H_mm':height,'rms_ppm':comp['candidate_rms_ppm'],'center_T':comp['candidate_center_T'],'gradient_T_m':comp['candidate_gradient_T_m'],'min_thickness_mm':d['min_thickness_mm'],'max_thickness_mm':d['max_thickness_mm'],'active_bound_count':d['box_stationarity']['active_bound_count']})
    validation=json.loads((a.BASE/'study/independent_validation.json').read_text())
    cross=[];point_changes=[]
    fig,axs=plt.subplots(2,3,figsize=(13.5,7.5),layout='constrained')
    for row_index,mat in enumerate(['sensors2024','ma2015']):
        previous=next(j for j in validation['jobs'] if j['material']==mat and j['shape']=='previous_H30_shape_at_H25')
        current=next(j for j in validation['jobs'] if j['material']==mat and j['shape']=='candidate' and j['result']['h_factor']==.25)
        before=np.load(a.BASE/'results'/previous['tag']/'field_192.npz');after=np.load(a.BASE/'results'/current['tag']/'field_192.npz')
        for key in ['r_mm','z_mm','weight_mm3']:np.testing.assert_array_equal(before[key],after[key])
        weights=after['weight_mm3']/after['weight_mm3'].sum()
        b=previous['result']['metrics']['192'];c=current['result']['metrics']['192']
        cross.append({'material':mat,'evaluation_H_mm':25,'previous_H30_shape_rms_ppm':b['rms_ppm'],'new_H25_shape_rms_ppm':c['rms_ppm'],'reoptimization_improvement_percent':100*(1-c['rms_ppm']/b['rms_ppm']),'previous_shape_center_T':b['center_T'],'new_shape_center_T':c['center_T'],'previous_shape_gradient_T_m':b['gradient_T_m'],'new_shape_gradient_T_m':c['gradient_T_m']})
        point_changes.append({'material':mat,'identical_physical_H25_points_and_weights':True,'weighted_RMS_difference':{key:float(np.sqrt(weights@((after[key]-before[key])**2))) for key in ['Br_T','Bz_T','Bmag_T','residual_ppm']},'note':'Both physical shapes evaluated at H25; residuals each use their own center normalization.'})
        residuals=[before['residual_ppm'],after['residual_ppm']];lim=max(float(abs(d).max()) for d in residuals)
        for col,(values,title) in enumerate(zip(residuals,['H30 shape evaluated at H25','Reoptimized H25 shape'])):
            plot=axs[row_index,col].tricontourf(after['r_mm'],after['z_mm']-H,values,levels=np.linspace(-lim,lim,31),cmap='RdBu_r')
            axs[row_index,col].set(xlabel='r (mm)',ylabel='z - 25 (mm)',title=f'{mat}: {title}',xlim=(0,5),ylim=(-1.5,1.5))
            fig.colorbar(plot,ax=axs[row_index,col],label='Residual ppm of own center')
        diff=after['residual_ppm']-before['residual_ppm'];lim=float(abs(diff).max())
        plot=axs[row_index,2].tricontourf(after['r_mm'],after['z_mm']-H,diff,levels=np.linspace(-lim,lim,31),cmap='RdBu_r')
        axs[row_index,2].set(xlabel='r (mm)',ylabel='z - 25 (mm)',title=f'{mat}: new minus previous shape',xlim=(0,5),ylim=(-1.5,1.5));fig.colorbar(plot,ax=axs[row_index,2],label='Residual ppm difference')
    fig.suptitle('Same H25 physical points and weights: effect of reoptimization')
    difference_figure='H30_shape_at_H25_comparison.png';fig.savefig(out/difference_figure,dpi=180);plt.close(fig)
    for filename,data in [('H30_vs_H25_summary.csv',rows),('H30_shape_at_H25_comparison.csv',cross)]:
        with (out/filename).open('w',newline='',encoding='utf-8-sig') as f:
            w=csv.DictWriter(f,fieldnames=data[0]);w.writeheader();w.writerows(data)
    hashes=json.loads((a.BASE/'fixtures/previous_H30_project_hashes.json').read_text());checks=[]
    for row in hashes:
        path=Path(row['path']);exists=path.is_file();same=hashlib.sha256(path.read_bytes()).hexdigest()==row['sha256'] if exists else None
        if same is False:raise AssertionError('Previous H30 project file changed: '+str(path))
        checks.append({'path':str(path),'present_on_this_host':exists,'unchanged':same})
    (a.BASE/'verification/previous_H30_project_preserved.json').write_text(json.dumps(checks,indent=2))
    return {'figure':figure,'difference_figure':difference_figure,'rows':rows,'same_H25_reoptimization_comparison':cross,'same_physical_points_comparison':point_changes,'center_thickness_mm':float(T+front[0]),'outer_thickness_mm':float(T+front[-1]),'changed_condition':'Only fixed ROI center H30 -> H25. Baseline geometry, back/magnet positions, bounds, materials, objective and constraints unchanged. Optimization restarts from flat8, not previous shape.','preserved_H30_files':len(checks)}
