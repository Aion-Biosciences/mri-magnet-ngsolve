"""Saved actual yoke boundary, two depth-buffer closeups and exact sections."""
import ast,copy,hashlib,json,sys
from pathlib import Path
import numpy as np
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent;R=P/'runs/opt_outer3_depth62_z36_20261101_v2'
sys.path.insert(0,str(R/'code'))
from design3d import connection_vertex_order
source=R/'results/endpoint_cold/case3d.json';cfg=json.loads(source.read_text());steel=cfg['layout']['solids'][0]
colors={'steel':'#87929e','outer':'#cf6266','center':'#4c91cc','near':'#9a78bc','ends':'#efad58','ROI':'#42a58d'}
# Reuse only the inspected, repository-native rendering functions; no top-level rendering side effects.
tree=ast.parse((D/'render_geometry.py').read_text());body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('cap_triangles','prism','render')]
ns=dict(np=np,to_rgb=to_rgb,colors=colors,cfg=cfg,Z=36.,HALF=31.,connection_vertex_order=connection_vertex_order)
exec(compile(ast.Module(body=body,type_ignores=[]),str(D/'render_geometry.py'),'exec'),ns)
prism,render=ns['prism'],ns['render']

def upper(vertices,faces,x,y):
 pts=np.column_stack([np.full(len(y),x),y]);out=np.full(len(y),-np.inf)
 for ids in faces:
  a=vertices[ids];A=(a[1:,:2]-a[0,:2]).T
  if abs(np.linalg.det(A))<1e-12:continue
  b=(pts-a[0,:2])@np.linalg.inv(A).T
  mask=(b.min(axis=1)>=-1e-9)&(b.sum(axis=1)<=1+1e-9)
  z=a[0,2]+b@(a[1:,2]-a[0,2]);out[mask]=np.maximum(out[mask],z[mask])
 assert np.isfinite(out).all()
 return out

fig,axs=plt.subplots(2,2,figsize=(14,10),layout='constrained');records=[]
for col,(label,idx,lo,hi) in enumerate([('Front / center',1,-11.,-10.),('Center / back',3,10.,11.)]):
 p,q=steel['profiles_mm'][idx:idx+2];clipped=copy.deepcopy(steel)
 clipped['profiles_mm']=[dict(y_mm=lo-2,vertices_mm=p['vertices_mm']),p,q,dict(y_mm=hi+2,vertices_mm=q['vertices_mm'])]
 clipped['y_interval_mm']=[lo-2,hi+2]
 vertices,faces,edges=prism(clipped);img,project=render([clipped],[1.15,-1.6,2.],show_roi=False)
 ax=axs[0,col];ax.imshow(img);ax.set_axis_off()
 box=np.array([[x,y,z] for x in (18,41) for y in (lo-2,hi+2) for z in (-12,1)])
 frame=project(box);ax.set_xlim(frame[:,0].min()-30,frame[:,0].max()+30);ax.set_ylim(frame[:,1].max()+30,frame[:,1].min()-30)
 yy=np.linspace(lo-2,hi+2,401);zz=upper(vertices,faces,30.,yy)
 m=project([[30,(lo+hi)/2,float(upper(vertices,faces,30.,np.array([(lo+hi)/2]))[0])]])[0]
 ax.annotate('1 mm transition',xy=m[:2],xytext=(m[0]+40,m[1]-90),fontsize=11,
             arrowprops=dict(arrowstyle='->',color='#8b5700'),color='#8b5700')
 angles=cfg['outer_angles_deg'][col:col+2]
 ax.set_title(f'{label}: {angles[0]:.4f} / {angles[1]:.4f} deg\nRight yoke; y={lo-2:g} to {hi+2:g} mm cutaway; magnets hidden')
 ax=axs[1,col];ax.axvspan(lo,hi,color='#ffe7a1',label='1 mm magnet gap / connected steel')
 ax.plot(yy,zz,color='#252f3c',lw=2,label='Actual triangulated upper surface')
 ax.axhline(-12,color='#68727d',ls='--',label='Yoke bottom')
 ax.set(xlabel='y [mm]',ylabel='z [mm]',title='Exact vertical section at x=30 mm',ylim=(-12.5,.5));ax.grid(alpha=.25);ax.legend(fontsize=8,loc='lower right')
 records.append(dict(connection=label,depth_cut_mm=[lo-2,hi+2],gap_mm=[lo,hi],section_x_mm=30.,minimum_section_thickness_mm=float(min(zz+12))))
fig.suptitle('Final yoke connections | actual saved geometry | orthographic closeups\nNumerical geometry validated separately; tool radius, sharp corners and machining tolerances remain unverified',fontsize=13)
target=R/'output/yoke_connection_detail.png';fig.savefig(target,dpi=190);plt.close(fig)
(R/'output/yoke_connection_detail_metadata.json').write_text(json.dumps(dict(source=str(source),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
 sections=records,new_field_solves=0,visibility_cuts_only=True,physical_geometry_changed=False),indent=2)+'\n')
print(json.dumps(dict(image=str(target),new_field_solves=0)))
