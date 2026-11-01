"""Render saved prism geometry with an opaque z-buffer; never perform a solve."""
import argparse, hashlib, json, sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

p=argparse.ArgumentParser();p.add_argument('--name',required=True);args=p.parse_args()
R=Path(__file__).resolve().parents[1]/'runs'/args.name
sys.path.insert(0,str(R/'code'))
from design3d import connection_vertex_order
source=R/'results/endpoint_cold/case3d.json';cfg=json.loads(source.read_text())
solids=cfg['layout']['solids'];assert len(solids)==97
D=float(cfg['depth_mm']);L=11.2;HALF=D/2;Z=float(cfg['ROI']['center_xyz_mm'][2])
colors={'steel':'#87929e','outer':'#cf6266','center':'#4c91cc','near':'#9a78bc','ends':'#efad58','ROI':'#42a58d'}
from matplotlib.colors import to_rgb

def cap_triangles(poly):
    # Ear clipping also handles the yoke's nonrectangular polygon.
    a=np.asarray(poly);indices=list(range(len(a)));tri=[]
    cross=lambda u,v:float(u[0]*v[1]-u[1]*v[0])
    area=sum(cross(a[i],a[(i+1)%len(a)]) for i in range(len(a)))
    sign=1 if area>0 else -1
    while len(indices)>3:
        found=False
        for k,b in enumerate(indices):
            aa=indices[k-1];c=indices[(k+1)%len(indices)]
            if sign*cross(a[b]-a[aa],a[c]-a[b])<=1e-10:continue
            def inside(q):
                return all(sign*cross(v-u,a[q]-u)>=-1e-10 for u,v in ((a[aa],a[b]),(a[b],a[c]),(a[c],a[aa])))
            if any(inside(q) for q in indices if q not in (aa,b,c)):continue
            tri.append([aa,b,c]);indices.pop(k);found=True;break
        assert found,'Invalid saved polygon'
    tri.append(indices);return tri

def prism(s):
    if s['name']=='steel':
        profiles=s['profiles_mm'];n=6;m=len(profiles)
        vertices=np.array([[x,p['y_mm'],z] for p in profiles for x,z in p['vertices_mm']])
        faces=cap_triangles(profiles[0]['vertices_mm'])+[[q+(m-1)*n for q in t] for t in cap_triangles(profiles[-1]['vertices_mm'])]
        edges=[]
        for k in range(m-1):
            for i in range(n):
                j=(i+1)%n;lo,hi=sorted((i,j),key=lambda k:connection_vertex_order(k+1));a=k*n+lo;b=k*n+hi;c=(k+1)*n+lo;d=(k+1)*n+hi
                faces.extend([[a,b,d],[a,d,c]])
                edges.extend([(k*n+i,k*n+j),(k*n+i,(k+1)*n+i)])
        edges.extend([((m-1)*n+i,(m-1)*n+(i+1)%n) for i in range(n)])
        return vertices,faces,edges
    poly=np.asarray(s['vertices_mm']);lo,hi=s['y_interval_mm'];n=len(poly)
    vertices=np.array([[x,y,z] for y in (lo,hi) for x,z in poly])
    faces=[t for t in cap_triangles(poly)]+[[q+n for q in t] for t in cap_triangles(poly)]
    edges=[]
    for i in range(n):
        j=(i+1)%n;faces += [[i,j,j+n],[i,j+n,i+n]]
        edges += [(i,j),(i+n,j+n),(i,i+n)]
    return vertices,faces,edges

def render(items,eye,show_roi=True):
    W,H=1500,1150;v=np.asarray(eye,dtype=float);v/=np.linalg.norm(v)
    right=np.cross([0.,0.,1.],v);right/=np.linalg.norm(right);up=np.cross(v,right)
    basis=np.column_stack([right,up,v]);data=[(s,*prism(s)) for s in items]
    extra=[np.array([[-10,-7,Z-3],[10,7,Z+4],[34,-HALF-4,0],[34,HALF+4,0]])] if show_roi else []
    bounds=np.concatenate([q[1] for q in data]+extra)@basis
    extent=np.ptp(bounds[:,:2],axis=0);scale=min((W-160)/extent[0],(H-160)/extent[1])
    middle=(bounds[:,:2].max(0)+bounds[:,:2].min(0))/2
    def project(points):
        q=np.asarray(points)@basis
        return np.column_stack([(q[:,0]-middle[0])*scale+W/2,H/2-(q[:,1]-middle[1])*scale,q[:,2]])
    depth=np.full((H,W),-np.inf);img=np.ones((H,W,3))
    def pixels(t):
        x0=max(0,int(np.floor(t[:,0].min())));x1=min(W-1,int(np.ceil(t[:,0].max())))
        y0=max(0,int(np.floor(t[:,1].min())));y1=min(H-1,int(np.ceil(t[:,1].max())))
        if x0>x1 or y0>y1:return None
        xx,yy=np.meshgrid(np.arange(x0,x1+1),np.arange(y0,y1+1))
        a,b,c=t;d=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
        if abs(d)<1e-12:return None
        u=((b[1]-c[1])*(xx-c[0])+(c[0]-b[0])*(yy-c[1]))/d
        w=((c[1]-a[1])*(xx-c[0])+(a[0]-c[0])*(yy-c[1]))/d
        inside=(u>=-1e-7)&(w>=-1e-7)&(u+w<=1+1e-7)
        return xx[inside],yy[inside],(u*a[2]+w*b[2]+(1-u-w)*c[2])[inside]
    light=np.array([.4,-.5,.8]);light/=np.linalg.norm(light)
    for s,verts,faces,edges in data:
        kind='steel' if s['name']=='steel' else ('outer' if 'inner' not in s['name'] else ('center' if s['segment']=='center' else ('near' if 'near' in s['segment'] else 'ends')))
        color=np.array(to_rgb(colors[kind]));screen=project(verts)
        for f in faces:
            hit=pixels(screen[f])
            if hit is None:continue
            x,y,z=hit;mask=z>depth[y,x];x,y,z=x[mask],y[mask],z[mask]
            normal=np.cross(verts[f[1]]-verts[f[0]],verts[f[2]]-verts[f[0]]);normal/=np.linalg.norm(normal)
            shade=.68+.32*abs(normal@light)
            depth[y,x]=z;img[y,x]=color*shade
    # Physical edges are visibility-tested against all opaque faces.
    for s,verts,faces,edges in data:
        screen=project(verts)
        for a,b in edges:
            aa,bb=screen[a],screen[b];n=max(2,int(np.linalg.norm(aa[:2]-bb[:2])*2))
            q=np.linspace(aa,bb,n);x=np.rint(q[:,0]).astype(int);y=np.rint(q[:,1]).astype(int)
            ok=(x>=0)&(x<W)&(y>=0)&(y<H);x,y,z=x[ok],y[ok],q[ok,2]
            ok=z>=depth[y,x]-.10;img[y[ok],x[ok]]*=.43
    # A convex ellipsoid has two surface layers. Store and composite both,
    # testing each against opaque geometry rather than sorting whole objects.
    if not show_roi:return img,project
    theta=np.linspace(0,np.pi,31);phi=np.linspace(0,2*np.pi,65)
    tt,pp=np.meshgrid(theta,phi,indexing='ij')
    axes=np.array(cfg['ROI']['full_dimensions_xyz_mm'])/2;center=np.array(cfg['ROI']['center_xyz_mm'])
    sphere=np.stack([np.sin(tt)*np.cos(pp),np.sin(tt)*np.sin(pp),np.cos(tt)],axis=-1)
    e=sphere*axes+center;proj=project(e.reshape(-1,3)).reshape(*e.shape)
    front=np.full((H,W),-np.inf);back=np.full((H,W),np.inf)
    for i in range(len(theta)-1):
        for j in range(len(phi)-1):
            for t in ([proj[i,j],proj[i+1,j],proj[i+1,j+1]],[proj[i,j],proj[i+1,j+1],proj[i,j+1]]):
                hit=pixels(np.array(t))
                if hit is None:continue
                x,y,z=hit;front[y,x]=np.maximum(front[y,x],z);back[y,x]=np.minimum(back[y,x],z)
    color=np.array(to_rgb(colors['ROI']))
    for layer in (back,front):
        visible=np.isfinite(layer)&(layer>depth)
        img[visible]=.72*img[visible]+.28*color
    return img,project

fig,axs=plt.subplots(1,2,figsize=(16,7.8),layout='constrained')
for ax,items,eye,title in [
    (axs[0],solids,[1.,-1.6,1.35],'Complete assembly: 96 magnets + one-piece yoke + ROI'),
    (axs[1],[s for s in solids if not s['name'].startswith('mag_inner')],[.8,-1.6,1.8],'Outer3 independent angles and connected yoke (inner hidden)')]:
    img,project=render(items,eye);ax.imshow(img);ax.set_axis_off();ax.set_title(title,fontsize=13,pad=8)
    roi=project([cfg['ROI']['center_xyz_mm']])[0]
    ax.annotate('Volume ROI at z=36 mm\n15 x 10 x 3 mm',xy=roi[:2],xytext=(roi[0]+190,roi[1]-70),
                fontsize=10,ha='center',arrowprops=dict(arrowstyle='-',color='#27745f'))
    origin=np.array([-40.,-HALF-4,-13.]) if ax is axs[0] else np.array([-24.,-HALF-4,0.])
    a=project([origin])[0]
    for k,label in enumerate('xyz'):
        end=project([origin+np.eye(3)[k]*9])[0]
        ax.annotate('',xy=end[:2],xytext=a[:2],arrowprops=dict(arrowstyle='->',color='#333333',lw=1.2))
        ax.text(end[0],end[1],label,fontsize=10)
    if ax is axs[1]:
        ax.text(.78,.04,'Outer: 3 x 20 mm; 2 x 1 mm gaps\n62 mm total',transform=ax.transAxes,fontsize=10,ha='center')
    else:
        ax.text(.5,.04,'Inner: 5 x 11.2 mm; 4 x 1.5 mm gaps',transform=ax.transAxes,fontsize=10,ha='center')

legend=[Patch(facecolor=colors[k],label=v) for k,v in [('center','Inner: center'),('near','Inner: near pair'),('ends','Inner: end pair'),('outer','Outer: front / center / back'),('steel','Steel yoke'),('ROI','Volume ROI (transparent)')]]
fig.legend(handles=legend,loc='lower center',ncol=6,frameon=False,bbox_to_anchor=(.5,.025),fontsize=10)
fig.suptitle(f'Depth{D:g}; ROI z36; 30 angles; orthographic equal spatial scale\nOuter front/center/back: '+', '.join(f'{v:.3f} deg' for v in cfg['outer_angles_deg']),fontsize=14)
fig.get_layout_engine().set(rect=(0,.09,1,.94))
target=R/'output/geometry_3d.png';fig.savefig(target,dpi=190);plt.close(fig)
metadata=dict(source=str(source),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
              magnets=96,inner_magnets=90,outer_magnets=6,segment_length_mm=L,gaps_mm=[1.5]*4,outer_gaps_mm=[1.,1.],
              depth_mm=D,projection='orthographic; opaque per-pixel depth buffer; transparent ellipsoid front/back layers',
              right_view='Inner magnets hidden for visibility only; six outer magnets and one-piece triangulated yoke shown',
              new_field_solves=0,output=str(target))
(R/'output/geometry_3d_metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
print(json.dumps(metadata))
