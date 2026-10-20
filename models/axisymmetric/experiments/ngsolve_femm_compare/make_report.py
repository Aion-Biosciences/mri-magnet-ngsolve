"""Generate pointwise comparison figures and machine-readable comparison tables."""
from pathlib import Path
import csv,json,platform,sys,time,hashlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import LogLocator,NullFormatter
from matplotlib.colors import TwoSlopeNorm
from PIL import Image
from axisym import BASE,fit_metrics,material_data,make_curve,MU0

OUT=BASE/'deliverables';OUT.mkdir(exist_ok=True)
started=time.perf_counter()
plt.rcParams.update({'font.size':10,'axes.titlesize':11,'figure.facecolor':'white','axes.spines.top':False,'axes.spines.right':False})
study=json.loads((BASE/'study_summary.json').read_text());runs={x['tag']:x for x in study['runs'] if 'error' not in x}
cases=['D80_H40_flat','D50_H25_best'];comparison=[];tables=[]
for case in cases:
    src=BASE/'inputs'/case;ref=json.loads((src/'reference.json').read_text());H=ref['H_mm']
    tag=f'{case}_kelvin_h0.25_p4';fine=runs[tag];n=192
    d=np.genfromtxt(src/f'femm_{n}.csv',delimiter=',',names=True);g=np.load(BASE/'results'/tag/f'field_{n}.npz');w=d['weight_mm3']/d['weight_mm3'].sum()
    fm,fr=fit_metrics(d,d['Br_T'],d['Bz_T'],ref['center_Bmag_T'],H)
    gm,gr=fit_metrics(d,g['Br_T'],g['Bz_T'],fine['metrics']['192']['center_T'],H)
    row={'case':case,'femm_mesh_factor':ref['mesh_factor'],'femm_center_mT':fm['center_T']*1000,'ng_center_mT':gm['center_T']*1000,'center_delta_ppm':(gm['center_T']/fm['center_T']-1)*1e6,'femm_gradient_T_m':fm['gradient_T_m'],'ng_gradient_T_m':gm['gradient_T_m'],'femm_rms_ppm':fm['rms_ppm'],'ng_rms_ppm':gm['rms_ppm'],'residual_delta_rms_ppm':float(np.sqrt(w@(gr-fr)**2))}
    deltas={name:g[name]-d[name] for name in ['Br_T','Bz_T','Bmag_T']}
    for name,arr in deltas.items():row[name+'_delta_rms_uT']=float(np.sqrt(w@arr**2)*1e6);row[name+'_delta_max_uT']=float(abs(arr).max()*1e6)
    comparison.append(row)
    with (OUT/f'{case}_pointwise.csv').open('w',newline='') as f:
        wr=csv.writer(f);wr.writerow(['r_mm','z_mm','weight_mm3','FEMM_Br_T','NG_Br_T','FEMM_Bz_T','NG_Bz_T','FEMM_Bmag_T','NG_Bmag_T','FEMM_residual_ppm','NG_residual_ppm','delta_residual_ppm'])
        wr.writerows(zip(d['r_mm'],d['z_mm'],d['weight_mm3'],d['Br_T'],g['Br_T'],d['Bz_T'],g['Bz_T'],d['Bmag_T'],g['Bmag_T'],fr,gr,gr-fr))
    fig,axs=plt.subplots(2,3,figsize=(15,8),layout='constrained')
    vals=[fr,gr,gr-fr,deltas['Br_T']*1e6,deltas['Bz_T']*1e6,deltas['Bmag_T']*1e6]
    titles=['FEMM residual (ppm)','NGSolve residual (ppm)','Residual difference (ppm)','Br difference (microtesla)','Bz difference (microtesla)','|B| difference (microtesla)']
    common=max(abs(fr).max(),abs(gr).max())
    for i,(ax,val,title) in enumerate(zip(axs.ravel(),vals,titles)):
        lim=common if i<2 else max(float(abs(val).max()),1e-10)
        artist=ax.tripcolor(d['r_mm'],d['z_mm'],val,shading='gouraud',cmap='RdBu_r',vmin=-lim,vmax=lim,rasterized=True)
        ax.set(xlabel='r (mm)',ylabel='z (mm)',title=title,xlim=(0,5),ylim=(H-1.5,H+1.5));ax.set_aspect('equal');fig.colorbar(artist,ax=ax,shrink=.85,pad=.03)
    fig.suptitle(f'{case.replace("_"," ")} | identical 192 x 192 volume points | NGSolve - FEMM\nMatched FEMM external-region model; residuals use each solution\'s own center field',fontsize=14)
    fig.savefig(OUT/f'{case}_differences.png',dpi=170);plt.close(fig)

for tag,r in runs.items():
    m=r['metrics']['192'];tables.append({'tag':tag,'case':r['case'],'boundary':r['boundary'],'L_m':r['L_m'],'h_factor':r['h_factor'],'order':r['order'],'tolerance':r['tol'],'elements':r['ne'],'dofs':r['ndof'],'center_mT':m['center_T']*1000,'gradient_T_m':m['gradient_T_m'],'rms_ppm_24':r['metrics']['24']['rms_ppm'],'rms_ppm_96':r['metrics']['96']['rms_ppm'],'rms_ppm_192':m['rms_ppm'],'nonlinear_s':r['times_s']['nonlinear'],'wall_s':r['times_s']['wall'],'iterations':len(r['nonlinear'])-1,'relative_residual':r['nonlinear'][-1]['relative_residual']})
for name,rows in [('comparison',comparison),('convergence',tables)]:
    (OUT/f'{name}.json').write_text(json.dumps(rows,indent=2))
    with (OUT/f'{name}.csv').open('w',newline='') as f:wr=csv.DictWriter(f,fieldnames=rows[0].keys());wr.writeheader();wr.writerows(rows)

fig,axs=plt.subplots(2,3,figsize=(15,8),layout='constrained')
for i,case in enumerate(cases):
    rows=[r for r in tables if r['case']==case];ax=axs[i,0]
    for p in [2,3,4]:
        rr=sorted([r for r in rows if '_kelvin_h' in r['tag'] and r['order']==p],key=lambda r:r['dofs'])
        ax.plot([r['dofs'] for r in rr],[r['rms_ppm_192'] for r in rr],'o-',label=f'p={p}')
    ref=json.loads((BASE/'inputs'/case/'reference.json').read_text());ax.axhline(ref['reference_metrics']['192']['after_linear_removal']['rms_ppm'],color='k',ls='--',label='FEMM saved')
    ax.set(xscale='log',xlabel='NGSolve degrees of freedom',ylabel='Residual RMS (ppm)',title=case.replace('_',' ')+' | matched boundary');ax.legend();ax.xaxis.set_major_locator(LogLocator(base=10,numticks=4));ax.xaxis.set_minor_formatter(NullFormatter())
    rr=[r for r in rows if r['boundary']=='finite' and r['h_factor']==.5];rr=sorted(rr,key=lambda r:r['L_m'])
    ax=axs[i,1];ax.plot([r['L_m'] for r in rr],[r['center_mT'] for r in rr],'o-',label='finite air');ax.axhline(runs[f'{case}_kelvin_h0.25_p4']['metrics']['192']['center_T']*1000,color='tab:red',ls='--',label='matched FEMM boundary');ax.set(xscale='log',xlabel='Finite air half-size L (m)',ylabel='Center |B| (mT)',title='Outer boundary changes the solution');ax.legend()
    ax=axs[i,2];ax.plot([r['L_m'] for r in rr],[r['rms_ppm_192'] for r in rr],'o-',label='finite air');ax.axhline(runs[f'{case}_kelvin_h0.25_p4']['metrics']['192']['rms_ppm'],color='tab:red',ls='--',label='matched FEMM boundary');ax.set(xscale='log',xlabel='Finite air half-size L (m)',ylabel='Residual RMS (ppm)',title='Boundary convergence in the objective');ax.legend()
    for ax in axs[i,1:]:
        ax.set_xticks([.24,.48,.96,1.92,3.84,7.68],['0.24','0.48','0.96','1.92','3.84','7.68']);ax.xaxis.set_minor_formatter(NullFormatter())
    for ax in axs[i]:ax.grid(alpha=.25)
fig.savefig(OUT/'convergence_and_boundary.png',dpi=170);plt.close(fig)

fig,axs=plt.subplots(1,3,figsize=(15,4.5),layout='constrained')
for i,case in enumerate(cases):
    p=BASE/'inputs'/case;ref=json.loads((p/'reference.json').read_text());R=ref['radius_mm'];H=ref['H_mm']
    if (p/'profile.csv').exists():d=np.genfromtxt(p/'profile.csv',names=True,delimiter=',');r=d['r_mm'];s=d['front_z_mm']
    else:r=np.linspace(0,R,49);s=np.zeros(49)
    ax=axs[i];ax.fill_between(r,-5,s,color='#909aab',label='Annealed carbon steel');ax.fill_between([0,R],-15,-5,color='#c44b53',label='N40, +z');theta=np.linspace(-np.pi/2,np.pi/2,193);ax.fill(5*np.cos(theta),H+1.5*np.sin(theta),color='#5ba6a2',label='ROI D10 / T3');ax.axhline(0,color='k',lw=.8,ls='--');ax.set(xlabel='r (mm)',ylabel='z (mm)',title=case.replace('_',' '));ax.set_aspect('equal');ax.legend(fontsize=8)
bh,mur,hc=material_data(BASE/'inputs/D80_H40_flat/initial_model.fem');x=np.linspace(0,bh[-1,0],800);c=make_curve(bh);axs[2].plot(x,c(x));axs[2].plot(bh[:,0],bh[:,1],'o',ms=3);axs[2].set(xlabel='B (T)',ylabel='H (A/m)',title='Same 29-point natural cubic H(B)',yscale='symlog');axs[2].grid(alpha=.25)
fig.savefig(OUT/'geometry_and_material.png',dpi=170);plt.close(fig)

qa=[]
for p in OUT.glob('*.png'):
    im=Image.open(p);arr=np.asarray(im.convert('RGB'));qa.append({'file':p.name,'width':im.width,'height':im.height,'std_rgb':float(arr.std()),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'pixel_review':'pending visual inspection'})
(OUT/'image_validation.json').write_text(json.dumps(qa,indent=2))
(OUT/'figure_generation_timing.json').write_text(json.dumps({'seconds':time.perf_counter()-started},indent=2))
print(json.dumps({'comparison':comparison,'figures':qa},indent=2))
