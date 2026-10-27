"""Create scientific figures from saved field samples and results, no solve."""
from pathlib import Path
import json,csv,time
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Ellipse
from matplotlib.colors import Normalize,TwoSlopeNorm
from case_spec import read_case,layout
R=Path(__file__).resolve().parents[1];OUT=R/'plots';OUT.mkdir(exist_ok=True)
ROI_CENTER=read_case()['ROI']['center_mm'][1]
plt.rcParams.update({'font.size':10,'axes.titlesize':13,'axes.labelsize':11,'figure.dpi':140,'savefig.dpi':180})

def load(name):return json.loads((R/'results'/name).read_text())

def draw_geometry(ax,angles,strengths,labels=False,filled=True):
    c=read_case();solids=layout(c)['solids']
    for s in solids:
        name=s['name'];vertices=np.asarray(s['vertices_mm'])
        steel=name=='steel';main=name in ('mag_left','mag_right')
        color='#82909d' if steel else ('#f4b75e' if main else '#f48e67')
        ax.add_patch(Polygon(vertices,closed=True,facecolor=color if filled else 'none',edgecolor='#273747',lw=.75,zorder=3))
        if steel:continue
        ctr=vertices.mean(axis=0)
        if main:
            theta=100 if name=='mag_left' else 260;length=6.
        else:
            i=int(name.split('_')[-1]);theta=angles[i];length=1.25
            if labels:ax.text(ctr[0],ctr[1]+1.8,str(c['geometry_mm']['inner_original_ids_1based'][i]),ha='center',va='bottom',fontsize=6.2,color='#182838',zorder=7)
        d=np.array([np.cos(np.deg2rad(theta)),np.sin(np.deg2rad(theta))])*length
        ax.annotate('',xy=ctr+d/2,xytext=ctr-d/2,arrowprops=dict(arrowstyle='-|>',lw=.7,color='#152b3f'),zorder=6)
    ax.add_patch(Ellipse((0,ROI_CENTER),10,2,fill=False,edgecolor='#dc2048',lw=1.6,zorder=7))
    ax.scatter([0],[ROI_CENTER],s=13,c='#dc2048',zorder=7)
    ax.set(xlim=(-50,50),ylim=(-14,max(60,ROI_CENTER+16)),xlabel='x (mm)',ylabel='z (mm)')
    ax.set_aspect('equal');ax.grid(alpha=.15)

def main():
    started=time.perf_counter()
    init=load('initial_metrics.json');opt=load('optimizer_result.json')
    init.update(load('initial_p2p.json'))
    final=load('validation_base.json');r=load('selected_candidate.json')['record']
    fields=[np.load(R/'results'/f'{tag}_field_map.npz') for tag in ('initial','final')]
    fig,axs=plt.subplots(1,2,figsize=(12,5.8),layout='constrained')
    for ax,dat,tag,record in zip(axs,fields,['Initial','Final candidate'],[init,r]):
        b=np.linalg.norm(dat['vectors'],axis=-1)*1000
        im=ax.pcolormesh(dat['x_mm'],dat['z_mm'],b,cmap='viridis',norm=Normalize(0,300),shading='auto',rasterized=True)
        draw_geometry(ax,record['angles_deg'],record['strengths'],filled=False)
        ax.set_title(tag+' |B| (fixed bodies)')
    fig.colorbar(im,ax=axs,label='|B| (mT); colors clipped at 300 mT',shrink=.83)
    fig.suptitle(f'2D infinite depth | 32 inner magnets | Fixed ellipse center (0,{ROI_CENTER:g}) mm',fontsize=14)
    fig.savefig(OUT/'field_initial_final.png');plt.close(fig)
    fig,axs=plt.subplots(1,2,figsize=(11.5,4.4),layout='constrained')
    for ax,tag,record in zip(axs,['initial','final'],[init,final]):
        dat=np.load(R/'results'/f'{tag}_ROI_map.npz')
        m=np.linalg.norm(dat['vectors'],axis=-1);ppm=(m/record['center_Bmag_T']-1)*1e6
        ppm=np.where(dat['ellipse_mask'],ppm,np.nan)
        limit=max(1.,float(np.nanmax(abs(ppm))))
        im=ax.pcolormesh(dat['x_mm'],dat['z_mm'],ppm,cmap='coolwarm',norm=TwoSlopeNorm(0,-limit,limit),shading='auto',rasterized=True)
        ax.add_patch(Ellipse((0,ROI_CENTER),10,2,fill=False,color='#273747',lw=.8));ax.scatter([0],[ROI_CENTER],s=9,c='k')
        ax.set(xlabel='x (mm)',ylabel='z (mm)',title=tag.capitalize()+f": RMS {record['RMS_ppm']:,.2f} ppm")
        ax.set_aspect('equal');fig.colorbar(im,ax=ax,label='Center-normalized deviation (ppm)',shrink=.8)
    fig.suptitle('Fixed 10 x 2 mm ellipse | Separate color scales | RMS uses area-mean normalization')
    fig.savefig(OUT/'ROI_ppm_initial_final.png');plt.close(fig)
    with (R/'results/optimizer_history.csv').open(newline='',encoding='utf8') as f:hist=[x for x in csv.DictReader(f) if x['feasible'].lower()=='true']
    ii=[0]+[int(x['iteration']) for x in hist]
    rr=[init['RMS_ppm']]+[float(x['RMS_ppm']) for x in hist]
    mm=[init['mean_B_T']*1000]+[float(x['mean_mT']) for x in hist]
    fig,axs=plt.subplots(2,1,figsize=(8.3,6),sharex=True,layout='constrained')
    split=0
    axs[0].plot(ii[:split+1],rr[:split+1],'o-',ms=3,color='#71859b',label='Initial all-right baseline')
    prior=opt['initial']
    axs[0].plot([split]+ii[split+1:],[prior['RMS_ppm']]+rr[split+1:],'o-',ms=3,color='#087f8c',label='Feasible iterates: mean |B| >=40mT')
    axs[0].scatter([ii[-1]],[final['RMS_ppm']],marker='*',s=130,c='#c72c42',zorder=5,label='Selected feasible candidate, cold validation')
    axs[0].set(ylabel='RMS / CV (ppm)',title='Fixed-ROI homogeneity optimization');axs[0].legend(fontsize=8)
    axs[1].plot(ii,mm,'o-',ms=3,color='#b18c70')
    axs[1].scatter([ii[-1]],[final['mean_B_T']*1000],marker='*',s=130,c='#c72c42',zorder=5)
    axs[1].axhline(40,ls='--',color='#c72c42',lw=1,label='40mT lower bound');axs[1].legend()
    axs[1].set(ylabel='Mean |B| (mT)',xlabel=f'z{ROI_CENTER:g} optimization iteration')
    for ax in axs:ax.grid(alpha=.25)
    fig.savefig(OUT/'optimization_history.png');plt.close(fig)
    fig,axs=plt.subplots(1,2,figsize=(12,5.7),layout='constrained')
    draw_geometry(axs[0],r['angles_deg'],r['strengths'],labels=True);axs[0].set_title('Final magnetic directions; original IDs;31/32,35-42 removed')
    axs[0].annotate('',xy=(0,ROI_CENTER),xytext=(0,0),arrowprops=dict(arrowstyle='<->',color='#4d5864',lw=.8))
    axs[0].text(1.4,ROI_CENTER/2,f'{ROI_CENTER:g} mm from yoke',rotation=90,fontsize=8,va='center',color='#4d5864')
    c=read_case();ctr=np.asarray(c['geometry_mm']['inner_centers_xz_mm'])
    sc=axs[1].scatter(ctr[:,0],ctr[:,1],c=r['strengths'],vmin=0,vmax=3,cmap='plasma',marker='s',s=170,edgecolors='#273747',lw=.6)
    for i,xy in enumerate(ctr):axs[1].text(xy[0],xy[1],str(c['geometry_mm']['inner_original_ids_1based'][i]),ha='center',va='center',fontsize=6.5,color='#152b3f' if r['strengths'][i]>1.5 else 'white')
    axs[1].set(xlabel='x (mm)',ylabel='z (mm)',title='Final source strength / baseline N40',xlim=(-24,24),ylim=(0,29));axs[1].set_aspect('equal');axs[1].grid(alpha=.15)
    fig.colorbar(sc,ax=axs[1],label='Virtual source multiplier s',shrink=.8)
    fig.savefig(OUT/'final_configuration.png');plt.close(fig)
    names=['initial','final_base','final_refined','final_expanded']
    records=[init,final,load('validation_refined.json'),load('validation_expanded.json')]
    base_map=np.load(R/'results/final_ROI_map.npz');mask=base_map['ellipse_mask'];bv=base_map['vectors'];bm=np.linalg.norm(bv,axis=-1)
    diffs=[]
    for label,rec in zip(['refined','expanded'],records[2:]):
        other=np.load(R/'results'/('final_ROI_map_'+label+'.npz'))
        assert np.array_equal(base_map['x_mm'],other['x_mm']) and np.array_equal(base_map['z_mm'],other['z_mm'])
        ov=other['vectors'];om=np.linalg.norm(ov,axis=-1)
        diffppm=((om/rec['mean_B_T']-1)-(bm/final['mean_B_T']-1))*1e6
        diffs.append(dict(case=label,center_Bmag_difference_mT=(rec['center_Bmag_T']-final['center_Bmag_T'])*1000,
            RMS_difference_ppm=rec['RMS_ppm']-final['RMS_ppm'],
            max_abs_Bx_difference_uT=float(np.max(abs(ov[...,0][mask]-bv[...,0][mask]))*1e6),
            max_abs_Bz_difference_uT=float(np.max(abs(ov[...,1][mask]-bv[...,1][mask]))*1e6),
            max_abs_Bmag_difference_uT=float(np.max(abs(om[mask]-bm[mask]))*1e6),
            max_abs_mean_normalized_ppm_residual_difference=float(np.max(abs(diffppm[mask]))),
            points=int(np.sum(mask)),sampling='Same401x161 bounding grid, restricted to ellipse;pointwise maxima, not weighted integral'))
    (R/'results/validation_differences.json').write_text(json.dumps(diffs,indent=2)+'\n')
    rows=[dict(case=name,center_mT=v['center_Bmag_T']*1000,mean_mT=v['mean_B_T']*1000,RMS_ppm=v['RMS_ppm'],
        p2p_mean_ppm=v.get('sampled_p2p_mean_ppm'),residual=v['state_solve']['final_relative_residual'],ndof=v.get('ndof')) for name,v in zip(names,records)]
    with (R/'results/comparison.csv').open('w',newline='',encoding='utf8') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    with (R/'results/final_magnets.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow(['id','original_id_1based','x_mm','z_mm','size_mm','magnetization_angle_deg','strength','Br_T','body_angle_deg'])
        br=4*np.pi*1e-7*1.05*969969
        for i,(xy,angle,s) in enumerate(zip(ctr,r['angles_deg'],r['strengths'])):w.writerow([i+1,c['geometry_mm']['inner_original_ids_1based'][i],*xy,3,angle,s,br*s,0])
    (R/'results/plot_arrays.json').write_text(json.dumps(dict(iterations=ii,RMS_ppm=rr,mean_mT=mm,
        iterates_may_be_infeasible=False,final_feasible_cold=dict(RMS_ppm=final['RMS_ppm'],mean_mT=final['mean_B_T']*1000),comparison=rows),indent=2)+'\n')
    (R/'results/plot_timing.json').write_text(json.dumps(dict(wall_s=time.perf_counter()-started,includes='read saved arrays;4 PNG figures;comparison and parameter CSV;no FEM solve'),indent=2)+'\n')
    print(json.dumps(dict(figures=[f.name for f in OUT.glob('*.png')],comparison=rows)))

if __name__=='__main__':main()
