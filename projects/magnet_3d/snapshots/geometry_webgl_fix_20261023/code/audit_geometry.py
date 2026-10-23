"""Audit saved geometry, prepare renderer-neutral opaque meshes. Never solves."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import sys,json,math,shutil,hashlib
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
import psutil
import ngsolve as ng
from netgen.occ import Box,Pnt,Axis,Dir
ROOT=Path(__file__).resolve().parents[1];SOURCE=ROOT.parent/'A60_3D_depth60_fixed12_20261023_0800'
psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS);ng.SetNumThreads(1)
for p in ['inputs','original','results','code','figures','viewer']: (ROOT/p).mkdir(parents=True,exist_ok=True)
sources=['config/case3d.json','inputs_2d/case_spec.py','code/geometry3d.py','code/plot_saved3d.py','runs/depth60_boundary480_p4/model.json','runs/depth60_boundary480_p4/result.json','runs/depth60_boundary480_p4/mesh.vol','figures/depth60_boundary480_p4/geometry_3d.png']
manifest=[]
for r in sources:
    source=SOURCE/r;dst=ROOT/('original/geometry_3d_legacy.png' if r.endswith('.png') else 'inputs/'+Path(r).name)
    digest=hashlib.sha256(source.read_bytes()).hexdigest()
    if dst.exists():assert hashlib.sha256(dst.read_bytes()).hexdigest()==digest
    else:shutil.copy2(source,dst)
    manifest.append({'source':str(source),'copy':str(dst.relative_to(ROOT)),'sha256':digest})
(ROOT/'provenance.json').write_text(json.dumps(manifest,indent=2)+'\n')
sys.path.insert(0,str(ROOT/'inputs'))
from case_spec import layout,interiors_overlap,polygon_distance
cfg=json.loads((ROOT/'inputs/case3d.json').read_text());model=json.loads((ROOT/'inputs/model.json').read_text())
plan=layout(cfg['source_config'],cfg['angles_deg'],cfg['centers_z_mm'],cfg['centers_x_mm']);half=cfg['depth_mm']/2
colors={'steel':'#8995a4','mag_left':'#df8830','mag_right':'#df8830','mag_inner_0':'#e2ae34','mag_inner_1':'#38a0bd','mag_inner_2':'#b176c6','mag_inner_3':'#72a755'}
labels={'steel':'Yoke','mag_left':'ML','mag_right':'MR',**{f'mag_inner_{i}':f'I{i+1}' for i in range(4)}}
scene=[];checks=[];mesh=ng.Mesh(str(ROOT/'inputs/mesh.vol'));cloud={n:set() for n in labels}
for el in mesh.Elements(ng.VOL):
    if el.mat in cloud:cloud[el.mat].update(v.nr for v in el.vertices)
for p in plan['solids']:
    name=p['name'];v2=np.asarray(p['vertices_mm']);v3=np.vstack([np.c_[v2[:,0],np.full(4,y),v2[:,1]] for y in [-half,half]])
    if name.startswith('mag_inner_'):
        i=int(name[-1]);x,z,s,t=cfg['centers_x_mm'][i],cfg['centers_z_mm'][i],cfg['sizes_mm'][i],cfg['angles_deg'][i]
        cad=Box(Pnt((x-s/2)*.001,-half*.001,(z-s/2)*.001),Pnt((x+s/2)*.001,half*.001,(z+s/2)*.001)).Rotate(Axis(Pnt(x*.001,0,z*.001),Dir(0,-1,0)),t)
    else:
        x0,z0=v2.min(axis=0);x1,z1=v2.max(axis=0);x,z=(x0+x1)/2,(z0+z1)/2;t=0;s=None
        cad=Box(Pnt(x0*.001,-half*.001,z0*.001),Pnt(x1*.001,half*.001,z1*.001))
    cadpts=np.asarray([tuple(v.p) for v in cad.vertices])*1000
    err=float(np.max(np.min(np.linalg.norm(v3[:,None,:]-cadpts[None,:,:],axis=2),axis=1)))
    assert err<1e-9
    # Stored mesh solid vertices must lie inside the same rotated prism.
    coords=np.asarray([mesh.vertices[i].point for i in sorted(cloud[name])])*1000
    ca,sa=math.cos(math.radians(t)),math.sin(math.radians(t))
    local=np.c_[(coords[:,0]-x)*ca+(coords[:,2]-z)*sa,coords[:,1],-(coords[:,0]-x)*sa+(coords[:,2]-z)*ca]
    if s is not None:bounds=np.array([s/2,half,s/2])
    else:bounds=np.array([(x1-x0)/2,half,(z1-z0)/2])
    excess=float(np.maximum(abs(local)-bounds,0).max());assert excess<1e-8
    a,b=v2[1]-v2[0],v2[3]-v2[0]
    expected=abs(a[0]*b[1]-a[1]*b[0])*cfg['depth_mm']*1e-9
    vol=model['geometry']['measured_volumes_m3'][name];assert abs(vol/expected-1)<1e-10
    checks.append({'name':name,'render_vs_OCC_vertex_max_mm':err,'mesh_vertices_checked':len(coords),'mesh_vertex_max_outside_mm':excess,'volume_relative_difference':vol/expected-1,'min_z_mm':float(v3[:,2].min()),'max_z_mm':float(v3[:,2].max())})
    quads=[[0,1,2,3],[4,7,6,5]]+[[i,i+4,(i+1)%4+4,(i+1)%4] for i in range(4)]
    triangles=[face[j] for face in quads for j in [0,1,2,0,2,3]]
    edges=[[i,(i+1)%4] for i in range(4)]+[[i+4,(i+1)%4+4] for i in range(4)]+[[i,i+4] for i in range(4)]
    scene.append({'name':name,'label':labels[name],'color':colors[name],'vertices_mm':v3.tolist(),'triangle_indices':triangles,'edges':edges,'center_mm':[x,0,z],
                  'magnetization_xyz':model['geometry']['directions_xyz'].get(name),'cross_section_size_mm':[float(bounds[0]*2),float(bounds[2]*2)],'angle_deg':t})
pairs=[]
for i,a in enumerate(plan['solids']):
    for b in plan['solids'][:i]:
        overlap=interiors_overlap(a['vertices_mm'],b['vertices_mm']);gap=polygon_distance(a['vertices_mm'],b['vertices_mm']);assert not overlap
        contact=gap<1e-8
        assert not contact or set([a['name'],b['name']]) in [set(['steel','mag_left']),set(['steel','mag_right'])]
        pairs.append({'a':a['name'],'b':b['name'],'interior_overlap':overlap,'distance_mm':gap,'intended_main_yoke_contact':contact})
payload={'title':'A60 — actual finite-depth solids','units':'mm','depth_mm':cfg['depth_mm'],'bounds_mm':[-30,30,-30,30,-5,19],
         'solids':scene,'roi':{'type':'cross_section_only','center_mm':[0,0,18],'semiaxes_xz_mm':[5,1],'color':'#087e82','objective_volume':None},
         'minimum_inner_clearance_mm':plan['minimum_clearance_mm'],'inner_yoke_gaps_mm':plan['actual_yoke_gaps_mm'],
         'source_run':'depth60_boundary480_p4','projection':'orthographic, equal physical scale on x/y/z','geometry_modified':False}
(ROOT/'viewer/scene.json').write_text(json.dumps(payload,indent=2)+'\n')
audit={'utc':datetime.now(timezone.utc).isoformat(),'checks':checks,'all_pairs':pairs,'minimum_inner_clearance_mm':plan['minimum_clearance_mm'],'actual_inner_yoke_gaps_mm':plan['actual_yoke_gaps_mm'],
       'ROI_vertical_separation_from_inner_mm':plan['ROI_vertical_separation_mm'],'minimum_ROI_z_mm':17,'mesh_generation':False,'field_solves':0,
       'finding':'Original plotted vertices match OCC and saved mesh. No unintended intersections. Two main magnets intentionally contact the yoke. Original mplot3d uses separate alpha=.6 collections, which can misorder faces.'}
(ROOT/'results/geometry_audit.json').write_text(json.dumps(audit,indent=2)+'\n')
print(json.dumps(audit))
