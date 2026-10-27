from pathlib import Path
import json,sys,os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.path import Path as MPath
from matplotlib.colors import LogNorm
from matplotlib.patches import Polygon,Ellipse,FancyArrowPatch
ROOT=Path(__file__).resolve().parent
def main(cid):
 s=next(s for s in json.loads((ROOT/'cases.json').read_text(encoding='utf-8')) if s['id']==cid)
 d=ROOT/'data'/cid;g=json.loads((d/'geometry.json').read_text(encoding='utf-8'))
 with np.load(d/'field_map.npz') as a:x=a['x_mm'];z=a['z_mm'];b=a['B']
 centers=np.array(g['inner_centers_xz_mm']);n=len(centers);c=np.array(g['full_components_xz']);vec=np.column_stack((c[:n],c[n:]));st=np.linalg.norm(vec,axis=1)
 poly=[np.array(g[k]) for k in ['steel_polygon','main_left_polygon','main_right_polygon']]
 half=g['inner_size_mm']/2
 poly += [c+np.array([[-half,-half],[half,-half],[half,half],[-half,half]]) for c in centers]
 pts=np.column_stack((x.ravel(),z.ravel()));mask=np.zeros(len(pts),bool);dist=np.full(len(pts),np.inf)
 for p in poly:
  mask|=MPath(np.vstack((p,p[0]))).contains_points(pts)
  for a,bb in zip(p,np.roll(p,-1,axis=0)):
   v=bb-a;t=np.clip((pts-a)@v/(v@v),0,1);dist=np.minimum(dist,np.linalg.norm(pts-a-t[:,None]*v,axis=1))
 mask=mask.reshape(x.shape);smask=mask|(dist.reshape(x.shape)<.3)
 plt.rcParams.update({'font.family':'DejaVu Sans','font.size':18,'axes.linewidth':.8,'svg.fonttype':'none'})
 fig,ax=plt.subplots(figsize=(6.5,6.6));fig.subplots_adjust(left=.14,right=.80,bottom=.13,top=.90)
 im=ax.pcolormesh(x,z,np.ma.array(np.linalg.norm(b,axis=-1)*1000,mask=mask),cmap='viridis',norm=LogNorm(1,3000),shading='nearest',rasterized=True)
 ax.streamplot(x[0],z[:,0],np.ma.array(b[:,:,0],mask=smask),np.ma.array(b[:,:,1],mask=smask),density=(3.6,3.6),color='white',linewidth=.48,arrowsize=.55,minlength=.07,zorder=3)
 for i,p in enumerate(poly):
  fill='#99a6b7' if i==0 else ('white' if i>=3 and st[i-3]<1e-12 else '#d2dae3')
  ax.add_patch(Polygon(p,facecolor=fill,edgecolor='#172b43',lw=.85,zorder=4))
  if i in [1,2]:
   v=np.array(g['main_left_direction_xz' if i==1 else 'main_right_direction_xz']);c=p.mean(axis=0)
   ax.add_patch(FancyArrowPatch(c-6*v,c+6*v,arrowstyle='-|>',mutation_scale=12,lw=1.4,color='#14233b',zorder=5))
  if i>=3 and st[i-3]>=1e-12:
   j=i-3;v=vec[j]/st[j];c=centers[j];ax.add_patch(FancyArrowPatch(c-1.05*v,c+1.05*v,arrowstyle='-|>',mutation_scale=4.5,shrinkA=0,shrinkB=0,lw=.85,color='#14233b',zorder=5))
 r=g['ROI'];ax.add_patch(Ellipse(r['center_mm'],r['width_mm'],r['thickness_mm'],fill=False,edgecolor='#ff38b8',lw=1.9,zorder=6))
 ax.set(xlabel='x [mm]',ylabel='z [mm]',xlim=(-46,46),ylim=(-14,s['axis_zmax_mm']),xticks=[-40,-20,0,20,40],yticks=[0,20,40,60]+([80,100] if s['axis_zmax_mm']==100 else []))
 ax.set_aspect('equal');ax.tick_params(labelsize=16)
 fig.suptitle(f'{cid}  |B| + streamlines; ROI z = {s["z_mm"]:.3f} mm',fontsize=13,y=.98)
 cb=fig.colorbar(im,ax=ax,fraction=.045,pad=.025,extend='both');cb.set_label('|B| [mT], log',fontsize=15)
 cb.set_ticks([1,10,100,1000,3000]);cb.set_ticklabels(['1','10','100','1000','3000']);cb.ax.tick_params(labelsize=12);cb.ax.minorticks_off()
 out=ROOT/'figures';out.mkdir(exist_ok=True);cards=ROOT/'cards';cards.mkdir(exist_ok=True)
 fig.savefig(out/(cid+'_flux_streamlines.png'),dpi=300,bbox_inches='tight')
 fig.savefig(out/(cid+'_flux_streamlines.svg'),dpi=300,bbox_inches='tight')
 cb.remove();fig._suptitle.set_visible(False);fig.subplots_adjust(right=.96,top=.98)
 fig.savefig(cards/(cid+'.png'),dpi=240,bbox_inches='tight',pad_inches=.02)
 plt.close(fig);print('plotted',cid,flush=True)
if __name__=='__main__':main(sys.argv[1])
