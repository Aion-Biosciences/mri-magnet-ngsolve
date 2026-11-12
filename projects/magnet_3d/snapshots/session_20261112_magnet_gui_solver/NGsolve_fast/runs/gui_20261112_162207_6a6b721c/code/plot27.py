"""Scientific figures from converged saved fields; no new solve."""
from pathlib import Path
import json,csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib.patches import Polygon,Circle,Ellipse
from matplotlib.colors import LogNorm
import geometry_renderer as renderer
ROOT=Path(__file__).resolve().parents[1];O=ROOT/'output'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
cfg=read(ROOT/'results/final_p5/case3d.json');best=read(ROOT/'best_feasible.json');summary=read(ROOT/'optimization_summary.json');ev=read(O/'evaluation.json')
items=[]
for d in cfg['layout']['solids']:
    if d['name']=='steel':
        arc=next(p for p in d['parts'] if p['kind']=='arc_support' and p['side']==1)
        rr,tt,a=arc['radius_mm'],arc['thickness_mm'],arc['alpha_rad'];beta=np.arcsin(tt/rr)
        t=np.linspace(a,beta,65);right=np.c_[20+rr*np.cos(t),-rr*np.sin(t)]
        left=right[::-1]*[-1,1]
        poly=np.vstack(([-20,0],[20,0],right,left))
        items.append(dict(name='steel',kind='prism',vertices_mm=poly.tolist(),y_interval_mm=[-35,35],smooth_arc_vertices=list(range(3,66))+list(range(68,131))))
    else:items.append(dict(d))
# Tessellate the exact analytic arc only for display; CAD and FEM keep true arcs.
for d in items:
    if d['kind']=='arc_support':
        rr,tt,a,side=d['radius_mm'],d['thickness_mm'],d['alpha_rad'],d['side']
        beta=np.arcsin(tt/rr);t=np.linspace(a,beta,65)
        poly=np.vstack(([0,0],np.c_[rr*np.cos(t),-rr*np.sin(t)],[0,-tt]))
        poly[:,0]=d['pivot_x_mm']+side*poly[:,0]
        d['kind']='prism';d['vertices_mm']=poly.tolist()
renderer.cfg=cfg
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':12,'figure.facecolor':'#f5f8fc','savefig.facecolor':'#f5f8fc','axes.grid':False})
def save(fig,name):fig.savefig(O/name,dpi=180);plt.close(fig)
def body(ax,y=0,face=False,arrows=False):
    for d in items:
        if not d['y_interval_mm'][0]<=y<=d['y_interval_mm'][1]:continue
        kind='steel' if d['name']=='steel' else ('small' if d['name'].startswith('inner3') else 'inner' if d['name'].startswith('inner') else 'outer')
        p=Circle(d['center_xz_mm'],d['radius_mm']) if d['kind']=='cylinder' else Polygon(d['vertices_mm'])
        p.set_facecolor(renderer.colors[kind] if face else 'none');p.set_edgecolor('#26384c' if face else 'white');p.set_linewidth(1.3)
        if not face:p.set_path_effects([pe.Stroke(linewidth=2.8,foreground='#26384c'),pe.Normal()])
        ax.add_patch(p)
        if arrows and d['name'] in cfg['magnets']:
            c=np.asarray(d['center_xz_mm']) if d['kind']=='cylinder' else np.mean(d['vertices_mm'],axis=0)
            b=np.array(cfg['magnets'][d['name']]['Br_xyz_T'])[[0,2]];b=b/np.linalg.norm(b)
            if d['kind']=='cylinder':L=d['radius_mm']*1.4
            else:
                vertices=np.asarray(d['vertices_mm']);L=.65*np.min(np.linalg.norm(np.roll(vertices,-1,axis=0)-vertices,axis=1))
            ax.annotate('',xy=c+b*L/2,xytext=c-b*L/2,arrowprops=dict(arrowstyle='-|>',color='#142638',lw=1.6))
fig,axs=plt.subplots(1,2,figsize=(15,7.4));fig.subplots_adjust(left=.02,right=.98,top=.85,bottom=.13)
for ax,eye,title in zip(axs,[[1,-1.7,1.1],[.2,-.3,1.7]],['Equal-scale oblique view','Continuous yoke with circular ends']):
    img,project=renderer.render(items,eye);ax.imshow(img);ax.axis('off');ax.set_title(title)
    proj=project([[0,0,0],[12,0,0],[0,12,0],[0,0,12]]);origin=np.array([170.,img.shape[0]-150.])
    for k,(label,color) in enumerate([('X','#bb453e'),('Y','#25855d'),('Z','#2868b5')],1):
        end=origin+proj[k,:2]-proj[0,:2]
        ax.annotate('',xy=end,xytext=origin,arrowprops=dict(arrowstyle='-|>',color=color,lw=1.6))
        ax.text(*(end+[7,-5]),label,color=color,fontsize=12,fontweight='bold')
fig.suptitle('70 mm rectangular magnet design | 27 inner angles; fixed outer16deg',fontsize=20,y=.97)
fig.text(.5,.90,'60 inner5mm +36 inner3mm N40 +2 fixed N35H | strengths 1 | ROI 15 x 15 x 3 mm at z = 40 mm',ha='center')
fig.text(.05,.06,f"Selected {best['label']} | {summary['stop_reason']} | yoke11.5 mm; circular radius30 mm; no slits",fontsize=12)
save(fig,'geometry_3d.png')
fig,axs=plt.subplots(3,1,figsize=(12,15));fig.subplots_adjust(left=.08,right=.97,top=.93,bottom=.08,hspace=.28)
for ax,y in zip(axs,[5.5,18,30]):
    body(ax,y,True,True);ax.set(xlim=(-58,58),ylim=(-15,46),xlabel='x [mm]',ylabel='z [mm]',title=f'y = {y:.3f} mm');ax.set_aspect('equal');ax.grid(alpha=.2)
    if abs(y)<7.5:ax.add_patch(Ellipse((0,40),15*np.sqrt(1-(y/7.5)**2),3*np.sqrt(1-(y/7.5)**2),fc='none',ec='#1d839f',lw=2))
fig.suptitle('Actual magnetization directions and support sections',fontsize=18)
fig.text(.5,.025,'5 mm: 5 x 12 mm, gaps 2.5 mm. 3 mm: 6 x 10 mm, gaps 2 mm.\nNo 3 mm magnets at y = 0. Front/back shared.',ha='center',fontsize=11)
save(fig,'magnetization_sections.png')
ff=np.load(O/'full_field_p5.npz');x,z,B=ff['x_mm'],ff['z_mm'],ff['B_T'];mag=np.linalg.norm(B,axis=-1)*1000
fig,ax=plt.subplots(figsize=(9,11));fig.subplots_adjust(left=.12,right=.96,top=.90,bottom=.21)
im=ax.pcolormesh(x,z,np.maximum(mag,1e-6),cmap='magma',norm=LogNorm(.05,2500),shading='auto')
ax.streamplot(x,z,B[:,:,0],B[:,:,2],density=2.2,color='#d9e4ee',linewidth=.55,arrowsize=.8);body(ax)
ax.add_patch(Ellipse((0,40),15,3,fc='none',ec='#7cffa4',lw=2));ax.annotate('ROI center z = 40 mm',xy=(7.5,40),xytext=(20,52),color='#b0ffca',bbox=dict(fc='#203046',alpha=.9),arrowprops=dict(arrowstyle='-',color='#7cffa4'))
ax.set(xlabel='x [mm]',ylabel='z [mm]',xlim=(-60,60),ylim=(-35,85));ax.set_aspect('equal')
fig.colorbar(im,ax=ax,orientation='horizontal',pad=.12,fraction=.045,label='Magnetic flux density |B| [mT], logarithmic scale')
fig.suptitle('Full field and flux lines | central section y = 0',fontsize=17)
fig.text(.06,.085,'Independent p5 field. Arrows follow the (Bx, Bz) projection; line spacing is a display choice.',fontsize=11)
fig.text(.06,.055,'Near-magnet fine features are not precision-certified; the p4/p5 center-axis check shows local differences.',fontsize=11)
fig.text(.06,.025,'Finite computational domain; no extrapolation. z = 0 is the central yoke upper surface.',fontsize=11)
save(fig,'full_field_flux.png')
u=ev['datasets']['p5']['uniformity'];g=np.array([u[k] for k in ('gx_T_m','gy_T_m','gz_T_m')]);grids=np.load(O/'p5_roi_sections.npz');sections=[]
for name,axes in [('xz',(0,2)),('yz',(1,2)),('xy',(0,1))]:
    p=grids[name+'_points_mm'];mask=grids[name+'_mask'];v=np.linalg.norm(grids[name+'_B_T'],axis=-1)*1000
    res=v-u['mean_mT']-np.einsum('...j,j->...',p-[0,0,40],g)
    sections.append((name,axes,p,np.where(mask,v,np.nan),np.where(mask,res,np.nan)))
lo=min(np.nanmin(s[3]) for s in sections);hi=max(np.nanmax(s[3]) for s in sections);lim=max(np.nanmax(abs(s[4])) for s in sections)
fig,axs=plt.subplots(2,3,figsize=(14,8));fig.subplots_adjust(left=.06,right=.87,top=.79,bottom=.13,hspace=.4,wspace=.25)
for col,(name,axes,p,v,res) in enumerate(sections):
    for row,values in enumerate([v,res]):
        ax=axs[row,col];im=ax.pcolormesh(p[:,:,axes[0]],p[:,:,axes[1]],values,shading='auto',cmap='viridis' if row==0 else 'RdBu_r',vmin=lo if row==0 else -lim,vmax=hi if row==0 else lim)
        ax.set(xlabel='xyz'[axes[0]]+' [mm]',ylabel='xyz'[axes[1]]+' [mm]',title=name.upper()+(' |B|' if row==0 else ' detrended residual'))
        if col==2:
            pos=ax.get_position();cax=fig.add_axes([.90,pos.y0,.015,pos.height]);fig.colorbar(im,cax=cax,label='mT')
fig.suptitle('Ellipsoid ROI field distribution | shared color scale in each row',fontsize=18)
fig.text(.06,.88,f"Mean {u['mean_mT']:.3f} mT | raw RMS {u['total_RMS_ppm']:,.0f} ppm | detrended RMS {u['residual_RMS_ppm']:,.0f} ppm",fontsize=13)
fig.text(.06,.045,'RMS uses 3D volume weights. Residual subtracts the 3D fitted linear gradient; it is not the original field uniformity.',fontsize=11)
save(fig,'ROI_uniformity_sections.png')
d4=np.load(O/'p4_axis_samples.npz');d5=np.load(O/'p5_axis_samples.npz');z=d5['z_mm']
fig,axs=plt.subplots(2,2,figsize=(13,8),gridspec_kw={'width_ratios':[1.6,1]});fig.subplots_adjust(left=.09,right=.97,top=.84,bottom=.16,hspace=.28,wspace=.28)
for col,limits in enumerate([(2,100),(30,46)]):
    for row in range(2):
        ax=axs[row,col];ax.set_xlim(*limits);ax.grid(alpha=.2);ax.axvspan(38.5,41.5,color='#178575',alpha=.12);ax.axvline(40,color='#178575',ls=':')
    for d,label,color,ls in [(d5,'p5','#1b6da9','-'),(d4,'p4','#db8c23','--')]:
        axs[0,col].plot(z,d['magnitude_T']*1000,label=label,color=color,ls=ls);axs[1,col].plot(z,d['direct_gradient_T_m'],color=color,ls=ls)
    axs[0,col].set_title('Air center axis' if col==0 else 'ROI vicinity: z = 30-46 mm');axs[0,col].legend();axs[1,col].set_xlabel('z [mm]');axs[1,col].axhline(0,lw=.7,color='gray')
    if col==1:
        mask=(z>=limits[0])&(z<=limits[1])
        for row,key,scale,pad in [(0,'magnitude_T',1000,.2),(1,'direct_gradient_T_m',1,.02)]:
            values=np.r_[d4[key][mask],d5[key][mask]]*scale;axs[row,col].set_ylim(values.min()-pad,values.max()+pad)
axs[0,0].set_ylabel('|B| [mT]');axs[1,0].set_ylabel('d|B|/dz [T/m]');fig.suptitle('Center-axis field and local gradient | x = y = 0',fontsize=20)
fig.text(.06,.07,'Local derivative of |B| from the saved field; distinct from the ROI volume-fitted 3D gradient.',fontsize=11)
near=ev['p4_p5_axis_comparison']['near2_30']
fig.text(.06,.035,f"z = 2-30 mm: p4/p5 max differences {near['maximum_field_delta_mT']:.1f} mT and {near['maximum_gradient_delta_T_m']:.1f} T/m; local peaks NOT certified.",fontsize=11)
save(fig,'center_axis_field_gradient.png')
with (O/'angles.csv').open('w',newline='',encoding='utf-8') as f:
    w=csv.writer(f);w.writerow(['variable','initial_deg','selected_deg','strength','abs_center_x_or_pivot_mm','center_z_or_pivot_mm','depth_group','physical_magnet_count'])
    for i,name in enumerate(cfg['variable_names']):
        group=[d for d in cfg['layout']['solids'] if cfg['magnets'].get(d['name'],{}).get('inner_variable')==i]
        d=next(v for v in group if v['center_xz_mm'][0]>0)
        mapping=[d['center_xz_mm'][0],d['center_xz_mm'][1],(('middle','adjacent_pair','end_pair') if d['section_side_mm']==5 else ('inner_pair','middle_pair','outer_pair'))[i%3],len(group)]
        w.writerow([name,np.rad2deg(read(ROOT/'config/initial_angles.json')['q'][i]),np.rad2deg(best['q'][i]),1,*mapping])
with (O/'magnetization.csv').open('w',newline='',encoding='utf8') as f:
    w=csv.writer(f);w.writerow(['magnet','material','center_x_mm','center_y_mm','center_z_mm','y_min_mm','y_max_mm','Br_x_T','Br_y_T','Br_z_T','strength','shared_variable'])
    for d in cfg['layout']['solids']:
        if d['name'] not in cfg['magnets']:continue
        m=cfg['magnets'][d['name']];p=np.mean(d['vertices_mm'],axis=0);lo,hi=d['y_interval_mm']
        w.writerow([d['name'],m['material'],p[0],(lo+hi)/2,p[1],lo,hi,*m['Br_xyz_T'],1,m.get('inner_variable',m.get('outer_variable'))])
metrics=['J','mean_mT','total_RMS_ppm','residual_RMS_ppm','gradient_norm_T_m']
with (O/'metrics.csv').open('w',newline='',encoding='utf-8') as f:
    w=csv.writer(f);w.writerow(['case',*metrics])
    for name,v in [('initial_p4',read(ROOT/'validation/initial_field.json')['initial_GPU']['metrics']),('selected_p4',best['result']['metrics']),('independent_p5',u)]:w.writerow([name,*[v[k] for k in metrics]])
print('Figures and CSVs saved; visual QA remains required.',flush=True)

# Actual selected contact endpoint: a single true CAD arc, no outer ledge.
a=cfg['outer_angle_rad'][0];E=np.array([20+30*np.cos(a),-30*np.sin(a)])
fig,axs=plt.subplots(1,2,figsize=(13,6));fig.subplots_adjust(left=.07,right=.97,top=.82,bottom=.20,wspace=.25)
for ax in axs:body(ax,0,True,False);ax.set_aspect('equal');ax.grid(alpha=.2);ax.set(xlabel='x [mm]',ylabel='z [mm]')
axs[0].set(xlim=(18,57),ylim=(-14,23),title=f'Right support | outer angle {np.rad2deg(a):.4f} deg')
axs[0].plot([20,E[0]],[0,E[1]],'k--',lw=1);axs[0].plot(20,0,'ko');axs[0].annotate('Fixed pivot (20, 0)',(20,0),xytext=(22,8),arrowprops=dict(arrowstyle='->'))
axs[0].annotate('R = 30 mm',(35,-30*np.sin(a)/2),xytext=(28,-6),fontsize=11)
axs[1].set(xlim=(E[0]-4,E[0]+3),ylim=(-12.1,E[1]+3),title='Coincident magnet / yoke / air endpoint')
axs[1].plot(*E,'ko',ms=5);axs[1].annotate('Shared endpoint',E,xytext=(E[0]-3,E[1]+1.7),arrowprops=dict(arrowstyle='->'),fontsize=11)
axs[1].annotate('',xy=(E[0]+1,-11.5),xytext=(E[0]+1,E[1]),arrowprops=dict(arrowstyle='<->'))
axs[1].text(E[0]+1.2,(-11.5+E[1])/2,f'{11.5+E[1]:.3f} mm',rotation=90,va='center')
fig.suptitle('Circular yoke end | selected geometry | no slits or microscopic ledge',fontsize=18)
fig.text(.06,.065,'Exact CAD contact and non-overlap checked. Arc samples here are for display only; FEM uses curved geometry.',fontsize=11)
fig.text(.06,.025,'Dimension: contact-end height above the bottom plane; not the local wall thickness normal to the curved edge.',fontsize=11)
save(fig,'yoke_arc_detail.png')
