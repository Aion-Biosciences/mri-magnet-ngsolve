"""Render catalog plots from stored arrays only. No FEM solve or mesh generation."""
from pathlib import Path
import json,csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.patches import Polygon,Ellipse
C=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text(encoding='utf8'))
data=read(C/'catalog_data.json');cases=data['cases']
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.titlesize':11,'axes.labelsize':10,'legend.fontsize':8,'figure.dpi':150,'savefig.dpi':220,'axes.spines.top':False,'axes.spines.right':False})
colors=['#187ead','#bb6826','#7258a3','#197b6d']
quality={};rows=[]
def save(fig,name):
 fig.savefig(C/'figures'/name,facecolor='white',bbox_inches='tight',pad_inches=.06);plt.close(fig)
def broken(v,e):
 v=v.copy();v[np.r_[False,np.diff(e)!=0]]=np.nan;return v
def axisdata(id,ds):
 return np.load(C/'data'/id/f'{ds}_axis_samples.npz'),np.load(C/'data'/id/f'{ds}_axis_elements.npz')['element']
for k,c in enumerate(cases):
 id=c['id'];z0=c['roi_z_mm'];f=c['final'];a=read(C/'data'/id/'axis_evaluation.json');q={}
 n4,e4=axisdata(id,'cold');n5,e5=axisdata(id,'p5');z=n4['z_mm']
 assert np.array_equal(z,n5['z_mm'])
 for label,lo,hi in [('near',2,30),('far',30,100),('ROI',z0-1.5,z0+1.5)]:
  mask=(z>=lo)&(z<=hi)
  q[label]={'Bmax_difference_mT':float(np.max(np.abs(n4['magnitude_T'][mask]-n5['magnitude_T'][mask]))*1000),'gradient_max_difference_T_m':float(np.max(np.abs(n4['direct_gradient_T_m'][mask]-n5['direct_gradient_T_m'][mask])))}
 q['center']=a['datasets']['cold']['center'];q['center_p5']=a['datasets']['p5']['center']
 q['center_fd_max_difference_T_m']=max(abs(v-q['center']['direct_gradient_T_m']) for v in q['center']['gradient_T_m_by_h'].values())
 q['roots_above30']={ds:[r for r in read(C/'data'/id/'axis_features.json')['element_local_roots'][ds] if r['z_mm']>=30] for ds in ['cold','p5']}
 q['all_sampled_gradients_negative_above30']=bool(np.all(n4['direct_gradient_T_m'][z>=30]<0) and np.all(n5['direct_gradient_T_m'][z>=30]<0))
 quality[id]=q
 with (C/'data'/id/'catalog_axis.csv').open('w',newline='',encoding='utf-8-sig') as h:
  w=csv.writer(h);w.writerow(['z_mm','Bx_p4_mT','By_p4_mT','Bz_p4_mT','Bmag_p4_mT','dBmag_dz_p4_T_m','Bmag_p5_mT','dBmag_dz_p5_T_m','element_p4','element_p5'])
  w.writerows(np.c_[z,n4['B_T']*1000,n4['magnitude_T']*1000,n4['direct_gradient_T_m'],n5['magnitude_T']*1000,n5['direct_gradient_T_m'],e4,e5])
 row=dict(case=id,run=c['run'],selected=c['selected'],ROI_z_mm=z0,variables=c['variables'],lower_row_shift_mm=c['lower_row_shift_mm'],total_iterations=c['total_iterations'],phase_iterations=c['phase_iterations'],termination_reason=c['termination']['reason'],independent_checks_passed=c['checks']['accepted'],strict_KKT_certified=False)
 for phase in ['initial','final']:
  for field in ['mean_mT','total_RMS_ppm','residual_RMS_ppm','gradient_norm_T_m','J']:row[phase+'_'+field]=c[phase][field]
 row.update(minimum_gap_mm=f['minimum_gap_mm'],mean_margin_mT=f['mean_mT']-28,minimum_gap_margin_mm=f['minimum_gap_mm']-.5,yoke_bottom_mm=3,outer_residual_min_mm=f['geometry_guard']['outer_remaining_thickness_mm'],axis_center_B_mT=q['center']['B_mT'],axis_center_gradient_T_m=q['center']['direct_gradient_T_m'],optimization_s=c['timing']['optimization_s'],overall_elapsed_s=c['timing']['overall_elapsed_s'])
 for i,v in enumerate(c['outer_front_center_back_deg']):row[['outer_yminus_deg','outer_center_deg','outer_yplus_deg'][i]]=v
 rows.append(row)
 # Whole x-z section: common logarithmic scale, actual central solid outlines.
 g=np.load(C/'data'/id/'global_xz.npz');cfg=read(C/'sources'/id/'results/endpoint_cold/case3d.json')
 fig,ax=plt.subplots(figsize=(5.4,4.9),layout='constrained')
 im=ax.pcolormesh(g['x_mm'],g['z_mm'],g['Bmag_mT'],cmap='viridis',norm=LogNorm(vmin=.1,vmax=2000),shading='auto',rasterized=True)
 for solid in cfg['layout']['solids']:
  if solid['y_interval_mm'][0]<=0<=solid['y_interval_mm'][1]:
   ax.add_patch(Polygon(solid['vertices_mm'],fill=False,lw=.8,edgecolor='white' if solid['name']=='steel' else '#f4bb42'))
 ax.add_patch(Ellipse((0,z0),15,3,fill=False,color='#fc4c75',lw=1.5))
 ax.annotate('ROI',xy=(8,z0),xytext=(23,z0+7),color='#fc4c75',fontsize=10,arrowprops={'arrowstyle':'->','color':'#fc4c75','lw':1})
 ax.axvline(0,color='white',lw=.7,ls=':');ax.set(xlim=(-55,55),ylim=(-15,75),xlabel='x [mm]',ylabel='z [mm]',title='Central section y = 0 | saved p4 field',aspect='equal')
 cb=fig.colorbar(im,ax=ax,shrink=.86,pad=.025,ticks=[.1,1,10,100,1000,2000]);cb.set_label('|B| [mT] (log scale)')
 save(fig,f'{id}_global_field.png')
 # ROI planes: actual coordinates, own magnitude scale, shared residual scale.
 fig,axs=plt.subplots(2,2,figsize=(9,3.95),layout='constrained')
 arrays=[np.load(C/'sources'/id/f'slice_depth62_final_{p}.npz') for p in ['02','01']]
 mags=[np.linalg.norm(a2['B_T'],axis=1)*1e3 for a2 in arrays];lo=min(m.min() for m in mags);hi=max(m.max() for m in mags)
 for j,(arr,plane,label) in enumerate(zip(arrays,[(0,2),(0,1)],['x-z, y = 0','x-y, z = ROI center'])):
  pts=arr['points_mm'];xx=np.unique(pts[:,plane[0]]);yy=np.unique(pts[:,plane[1]])
  for i,(v,cm,vmin,vmax,title,unit) in enumerate([(mags[j],'viridis',lo,hi,'|B|','mT'),(arr['detrended_ppm'],'RdBu_r',-30000,30000,'3D-fit residual','ppm')]):
   grid=np.full((len(yy),len(xx)),np.nan);grid[np.searchsorted(yy,pts[:,plane[1]]),np.searchsorted(xx,pts[:,plane[0]])]=v
   ax=axs[i,j];im=ax.pcolormesh(xx,yy,grid,cmap=cm,vmin=vmin,vmax=vmax,shading='auto',rasterized=True)
   ax.set(xlabel='x [mm]',ylabel=('z [mm]' if j==0 else 'y [mm]'),title=f'{label} | {title}')
   fig.colorbar(im,ax=ax,pad=.02,shrink=.9).set_label(unit)
 save(fig,f'{id}_roi.png')
 # Axis, whole range plus high-region zoom. Avoid false joins across element boundaries.
 fig,axs=plt.subplots(2,2,figsize=(9,5.5),layout='constrained')
 for j,(lim,title) in enumerate([((2,100),'Full range; shaded zone is not peak-certified'),((30,100),'Upper region detail')]):
  for ds,n,e,col in [('p4',n4,e4,'#1676a5'),('p5',n5,e5,'#dd8226')]:
   axs[0,j].plot(z,broken(n['magnitude_T']*1000,e),color=col,lw=1.05,label=ds)
   axs[1,j].plot(z,broken(n['direct_gradient_T_m'],e),color=col,lw=.95,label=ds)
  for i in range(2):
   ax=axs[i,j];ax.set_xlim(*lim);ax.axvspan(z0-1.5,z0+1.5,color='#24a88a',alpha=.18);ax.axvline(z0,color='#148f76',ls='--',lw=.7);ax.grid(alpha=.2)
   if j==0:ax.axvspan(2,30,color='#efb64d',alpha=.13)
   if j==1:
    vals=np.r_[n4['magnitude_T'][z>=30]*1000,n5['magnitude_T'][z>=30]*1000] if i==0 else np.r_[n4['direct_gradient_T_m'][z>=30],n5['direct_gradient_T_m'][z>=30]]
    span=vals.max()-vals.min();ax.set_ylim(vals.min()-.05*span,vals.max()+.08*span)
  axs[0,j].set_title(title);axs[0,j].legend(loc='upper right');axs[1,j].axhline(0,color='#999999',lw=.6);axs[1,j].set_xlabel('z [mm] from central yoke top')
  axs[0,j].set_ylabel('|B| [mT]');axs[1,j].set_ylabel('d|B|/dz [T/m]')
 save(fig,f'{id}_axis.png')
with (C/'comparison.csv').open('w',newline='',encoding='utf-8-sig') as h:
 w=csv.DictWriter(h,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
(C/'axis_quality.json').write_text(json.dumps(quality,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
# Initial-final comparisons within each own ROI.
fig,axs=plt.subplots(1,3,figsize=(9,3),layout='constrained')
for j,(field,title,scale) in enumerate([('total_RMS_ppm','Raw RMS [ppm]',1),('mean_mT','Volume mean |B| [mT]',1),('J','Objective J [x 1e-5]',1e5)]):
 ax=axs[j]
 for i,c in enumerate(cases):
  ax.plot([i,i],[c['initial'][field]*scale,c['final'][field]*scale],color=colors[i],lw=2)
  ax.scatter(i,c['initial'][field]*scale,marker='o',facecolor='white',edgecolor=colors[i],s=45,zorder=3)
  ax.scatter(i,c['final'][field]*scale,marker='o',color=colors[i],s=45,zorder=3)
 ax.set_xticks(range(4),[f"{c['id']} / z{c['roi_z_mm']}" for c in cases]);ax.set_title(title);ax.grid(axis='y',alpha=.2)
 if field=='J':ax.set_yscale('log')
fig.suptitle('Open circle: initial | Filled circle: adopted candidate (each own ROI)',fontsize=11)
save(fig,'overview.png')
# Overlay, common axis range; all four stored fields.
fig,axs=plt.subplots(2,2,figsize=(9,5.8),layout='constrained')
for j,(lim,title) in enumerate([((2,100),'Full range (near-field peaks not certified)'),((30,100),'Upper region detail')]):
 for i,c in enumerate(cases):
  n,e=axisdata(c['id'],'cold');z=n['z_mm'];a=quality[c['id']]['center'];lab=f"{c['id']}: ROI z{c['roi_z_mm']}"
  axs[0,j].plot(z,broken(n['magnitude_T']*1000,e),color=colors[i],lw=1,label=lab)
  axs[1,j].plot(z,broken(n['direct_gradient_T_m'],e),color=colors[i],lw=1)
  axs[0,j].scatter(c['roi_z_mm'],a['B_mT'],color=colors[i],s=25,zorder=4)
  axs[1,j].scatter(c['roi_z_mm'],a['direct_gradient_T_m'],color=colors[i],s=25,zorder=4)
 for i in range(2):
  axs[i,j].set_xlim(*lim);axs[i,j].grid(alpha=.2)
  if j==0:axs[i,j].axvspan(2,30,color='#efb64d',alpha=.13)
 axs[0,j].set_title(title);axs[0,j].set_ylabel('|B| [mT]');axs[1,j].set_ylabel('d|B|/dz [T/m]');axs[1,j].set_xlabel('z [mm]');axs[0,j].legend(fontsize=8)
axs[0,1].set_ylim(0,75);axs[1,1].set_ylim(-6.6,.5)
save(fig,'axis_comparison.png')
print(json.dumps({k:dict(center=v['center'],ROI_difference=v['ROI'],near_difference=v['near'],roots_above30=v['roots_above30']) for k,v in quality.items()}))
