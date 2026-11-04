"""Actual fused CAD closeup and exact sections of the local slit model."""
import argparse,ast,hashlib,json
from pathlib import Path
import numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb
p=argparse.ArgumentParser();p.add_argument('--initial',action='store_true');a=p.parse_args()
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent;R=P/'runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1'
phase='initial' if a.initial else 'final';source=R/('config/case3d.json' if a.initial else 'results/endpoint_cold/case3d.json')
cfg=json.loads(source.read_text());steel=cfg['layout']['solids'][0]
surface=dict(np.load(R/'validation/slit_geometry'/(phase+'_surface.npz')))
colors={'steel':'#87929e','outer':'#cf6266','center':'#4c91cc','near':'#9a78bc','ends':'#efad58','ROI':'#42a58d'}
tree=ast.parse((D/'render_geometry.py').read_text());body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('cap_triangles','prism','render')]
ns=dict(np=np,to_rgb=to_rgb,colors=colors,cfg=cfg,Z=float(cfg['ROI']['center_xyz_mm'][2]),HALF=52.,yoke_surface=surface)
exec(compile(ast.Module(body=body,type_ignores=[]),str(D/'render_geometry.py'),'exec'),ns)
fig,axs=plt.subplots(2,2,figsize=(13,10),layout='constrained')
img,project=ns['render']([steel],[1.1,-1.7,1.6],show_roi=False)
ax=axs[0,0];ax.imshow(img);ax.set_axis_off();ax.set_title('Actual one-piece yoke; magnets hidden\nOnly the two outer chamfer zones are slit')
ax=axs[0,1];ax.imshow(img);ax.set_axis_off()
box=np.array([[x,y,z] for x in (19,41) for y in (-34,-29) for z in (-15,1)])
b=project(box);ax.set_xlim(b[:,0].min()-10,b[:,0].max()+10);ax.set_ylim(b[:,1].max()+10,b[:,1].min()-10)
q=project([[40,-31.5,-10.2]])[0]
ax.annotate('Air slit; 1 mm in y\nFloor z = -12 mm',xy=q[:2],xytext=(q[0]-155,q[1]-70),fontsize=10,
 arrowprops=dict(arrowstyle='->',color='#9c5a00'),color='#9c5a00')
ax.set_title('Right/front slit closeup\nContinuous bottom: z = -15 to -12 mm (3 mm)')
angles=np.deg2rad(cfg['outer_angles_deg']);xi=40-20*np.cos(angles);za=-20*np.sin(angles)
for col,(lo,hi,k) in enumerate([(-32,-31,0),(-11,-10,1)]):
 ax=axs[1,col];yy=np.linspace(lo-2,hi+2,1001);zz=np.zeros_like(yy);x=30.
 zz[yy<=lo]=za[k]*(x-xi[k])/(40-xi[k]);zz[yy>=hi]=za[k+1]*(x-xi[k+1])/(40-xi[k+1])
 zz[(yy>lo)&(yy<hi)]=-12.
 ax.fill_between(yy,-15,zz,color=colors['steel'],alpha=.75,label='Steel')
 ax.plot(yy,zz,color='#25313d',lw=1.8);ax.axhline(-15,color='#25313d',lw=1.8)
 ax.axvspan(lo,hi,color='#f4d76a',alpha=.18,label='1 mm magnet gap / slit')
 ax.annotate('',xy=((lo+hi)/2,-12),xytext=((lo+hi)/2,-15),arrowprops=dict(arrowstyle='<->',color='#25313d'))
 ax.text(hi+.2,-13.7,'3 mm bottom',fontsize=10)
 ax.set(xlabel='y [mm]',ylabel='z [mm]',ylim=(-15.5,1),title=f'Exact section x = 30 mm; slit y = {lo} to {hi} mm')
 ax.grid(alpha=.2);ax.legend(loc='upper right',fontsize=9)
fig.suptitle(f'{phase.capitalize()} localized slits | bottom and central yoke remain connected\nActual CAD surface and exact planar sections; machining details remain unverified',fontsize=13)
target=R/'output'/('yoke_slit_detail_initial.png' if a.initial else 'yoke_connection_detail.png')
fig.savefig(target,dpi=190);plt.close(fig)
(target.with_suffix('.json')).write_text(json.dumps(dict(source=source.relative_to(R).as_posix(),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
 actual_CAD_surface=True,new_field_solves=0,slit_floor_z_mm=-12,bottom_thickness_mm=3),indent=2)+'\n')
print(json.dumps(dict(image=str(target),new_field_solves=0)))
