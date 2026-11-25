from pathlib import Path
import json,numpy as np
from matplotlib.colors import to_rgb
O=Path(__file__).resolve().parents[1]
cfg=json.loads((O/'config/case3d.json').read_text());solids=cfg['layout']['solids'];D=70.;HALF=35.;Z=float(cfg['ROI']['center_xyz_mm'][2])
colors={'steel':'#8799b0','outer':'#d66762','large':'#e2a555','small':'#409c8e','inner':'#e2a555','ROI':'#5599da'}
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
    lo,hi=s['y_interval_mm']
    if s['kind']=='cylinder':
        a=np.linspace(0,2*np.pi,65)[:-1];x,z=s['center_xz_mm'];r=s['radius_mm']
        poly=np.c_[x+r*np.cos(a),z+r*np.sin(a)]
    else:poly=np.asarray(s['vertices_mm'])
    n=len(poly);vertices=np.array([[x,y,z] for y in (lo,hi) for x,z in poly],dtype=float)
    faces=[t for t in cap_triangles(poly)]+[[q+n for q in t] for t in cap_triangles(poly)]
    edges=[]
    for i in range(n):
        j=(i+1)%n;faces += [[i,j,j+n],[i,j+n,i+n]];edges += [(i,j),(i+n,j+n)]
        if s['kind']!='cylinder' and i not in s.get('smooth_arc_vertices',[]):edges.append((i,i+n))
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
        kind='steel' if s['name']=='steel' else ('outer' if s['name'].startswith('outer') else ('inner' if s['name'].startswith('inner') else ('large' if s['name'].startswith('large') else 'small')))
        if s['name'].startswith('inner3'):kind='small'
        color=np.array(to_rgb('#c0c6cd' if cfg['magnets'].get(s['name'],{}).get('strength',1)<1e-8 else colors[kind]));screen=project(verts)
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

