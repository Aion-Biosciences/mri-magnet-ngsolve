"""Common scientific map style; uses saved numerical grids only."""
from pathlib import Path
import json, numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.patches import Polygon,Ellipse
from matplotlib.path import Path as MPath
R=Path(__file__).resolve().parent
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'svg.fonttype':'none'})
(R/'cards').mkdir(exist_ok=True)
for c in json.loads((R/'cases.json').read_text(encoding='utf-8')):
 d=R/'data'/c['id'];cfg=json.loads((d/'config.json').read_text(encoding='utf-8'));q=np.load(d/'map.npz');x=q['x_mm'];z=q['z_mm'];bv=q['B_T'];mag=np.linalg.norm(bv,axis=2)*1000
 assert np.isfinite(mag).all();xx,zz=np.meshgrid(x,z);inside=np.zeros(xx.shape,bool)
 for s in cfg['layout']['solids']:inside|=MPath(np.asarray(s['vertices_mm'])).contains_points(np.c_[xx.ravel(),zz.ravel()]).reshape(xx.shape)
 fig,ax=plt.subplots(figsize=(4.4,2.45));fig.subplots_adjust(left=.12,right=.97,bottom=.17,top=.98)
 ax.pcolormesh(x,z,np.maximum(mag,1e-10),norm=LogNorm(1,3000),cmap='viridis',shading='auto',rasterized=True)
 u=np.ma.array(bv[:,:,0],mask=inside);v=np.ma.array(bv[:,:,2],mask=inside)
 ax.streamplot(x,z,u,v,density=(2.8,2.8),color='white',linewidth=.28,arrowsize=.3,maxlength=6)
 for s in cfg['layout']['solids']:
  pts=np.asarray(s['vertices_mm']);steel=s['name']=='steel';ax.add_patch(Polygon(pts,closed=True,facecolor=(.7,.75,.8,.18) if steel else 'none',edgecolor='#e4e8ed' if steel else '#18252e',lw=.7))
  m=cfg['magnets'].get(s['name'])
  if m:
   br=np.asarray(m['Br_xyz_T']);br=br[[0,2]];norm=np.linalg.norm(br)
   if norm>1e-12:
    center=pts.mean(0);size=min(np.linalg.norm(np.roll(pts,-1,axis=0)-pts,axis=1));a=br/norm*size*.65
    ax.annotate('',xy=center+a/2,xytext=center-a/2,arrowprops=dict(arrowstyle='-|>',color='#111111',lw=.65,mutation_scale=5),zorder=5)
 ax.add_patch(Ellipse((0,c['ROI_z_mm']),c['ROI_width_mm'],c['ROI_height_mm'],fill=False,ec='#ff61bc',lw=1.1,zorder=6))
 ax.set(xlim=(-52,52),ylim=(z.min(),z.max()),xlabel='x [mm]',ylabel='z [mm]');ax.set_aspect('equal');ax.tick_params(labelsize=7,pad=2)
 ax.axhline(0,color='#eeeeee',lw=.4,ls='--');ax.text(.01,.99,f"y=0 | z: {z.min():g}..{z.max():g} mm",transform=ax.transAxes,va='top',fontsize=6.4,color='white')
 fig.savefig(R/'cards'/f"{c['id']}.png",dpi=320);fig.savefig(R/'cards'/f"{c['id']}.pdf",dpi=250);plt.close(fig)
 print(c['id'],flush=True)
palette=plt.get_cmap('viridis')(np.linspace(0,1,256)).tolist();(R/'palette.json').write_text(json.dumps(palette),encoding='utf-8')
