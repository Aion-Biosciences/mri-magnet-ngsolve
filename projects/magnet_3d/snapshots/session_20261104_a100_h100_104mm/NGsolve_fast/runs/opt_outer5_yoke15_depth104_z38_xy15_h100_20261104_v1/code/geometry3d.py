"""Exact source polygons extruded to the configured depth; inputs in mm."""
import json,time
from pathlib import Path
import numpy as np
import ngsolve as ng
from netgen.occ import Pnt,Vec,Segment,Wire,Face,Box,Glue,OCCGeometry,Sew,Solid
from design3d import connection_tetrahedra,yoke_volume_mm3
ROOT=Path(__file__).resolve().parents[1]
def box(a):
    return Box(Pnt(*(np.array(a[:3])*.001)),Pnt(*(np.array(a[3:])*.001)))
def polygon_area(v):
    v=np.asarray(v);return abs(np.sum(v[:,0]*np.roll(v[:,1],-1)-v[:,1]*np.roll(v[:,0],-1)))/2
def polygon_face(points):
    pts=[Pnt(*p) for p in points]
    return Face(Wire([Segment(p,pts[(i+1)%len(pts)]) for i,p in enumerate(pts)]))
def tetra_solid(points):
    points=np.asarray(points);center=points.mean(0);faces=[]
    for ids in ((0,1,2),(0,1,3),(0,2,3),(1,2,3)):
        tri=points[list(ids)]
        if np.cross(tri[1]-tri[0],tri[2]-tri[0])@(tri.mean(0)-center)<0:tri=tri[::-1]
        faces.append(polygon_face(tri))
    return Solid(Sew(faces,tolerance=1e-9))
def yoke_parts(data):
    pieces=[]
    for i,(p,q) in enumerate(zip(data['profiles_mm'][:-1],data['profiles_mm'][1:])):
        lo=p['y_mm'];hi=q['y_mm']
        if i%2==0:
            f=polygon_face([[x*.001,lo*.001,z*.001] for x,z in p['vertices_mm']])
            pieces.append(f.Extrude(Vec(0,(hi-lo)*.001,0)))
        else:
            floor=float(data['slit_floor_z_mm']);bottom=min(v[1] for v in p['vertices_mm'])
            assert abs(floor-bottom-data['connected_base_thickness_mm'])<1e-10
            pieces.append(box([-40.,lo,bottom,40.,hi,floor]))
            xa=p['vertices_mm'][3][0];xb=q['vertices_mm'][3][0]
            f=polygon_face([[x*.001,y*.001,floor*.001] for x,y in ((-xa,lo),(xa,lo),(xb,hi),(-xb,hi))])
            pieces.append(f.Extrude(Vec(0,0,-floor*.001)))
    return pieces

def yoke_shape(data):
    pieces=yoke_parts(data);fused=pieces[0]
    for part in pieces[1:]:fused=fused+part
    assert len(fused.solids)==1,'Yoke must remain one connected solid'
    fused.mat('steel')
    return fused


def roi_air_boxes_mm(cfg):
    center=np.asarray(cfg['ROI']['center_xyz_mm'],float)
    half=np.asarray(cfg['ROI']['full_dimensions_xyz_mm'],float)/2
    assert np.all(half>0) and np.all(center[:2]==0.)
    policy=cfg.get('air_partition_policy','original')
    column_bottom=12. if policy=='avoid_magnet_cuts_v1' else center[2]-17
    roi_half=half+np.array([.5,0.,.5])
    column_half=half[:2]+np.array([2.5,1.])
    roi=np.r_[center-roi_half,center+roi_half].tolist()
    column=[-column_half[0],-column_half[1],column_bottom,column_half[0],column_half[1],center[2]+18]
    return column,roi

def make_geometry(cfg,extent_mm,scale,emit):
    start=time.perf_counter();depth=cfg['depth_mm'];solids=[];expected={}
    for data in cfg['layout']['solids']:
        low,high=data['y_interval_mm']; length=high-low
        name=data['name']
        if name=='steel':
            obj=yoke_shape(data);volume=yoke_volume_mm3(data)*1e-9
        else:
            face=polygon_face([[x*.001,low*.001,z*.001] for x,z in data['vertices_mm']])
            obj=face.Extrude(Vec(0,length*.001,0));volume=polygon_area(data['vertices_mm'])*length*1e-9
        obj.mat(name)
        obj.faces.name='interface';obj.maxh=(3. if name=='steel' else 2.4)*scale*.001
        obj.faces.maxh=2.4*scale*.001
        solids.append(obj);expected[name]=volume
    union=solids[0]
    for s in solids[1:]:union=union+s
    outer=box([-extent_mm]*3+[extent_mm]*3);outer.faces.name='outer'
    half=depth/2
    near=box([-53,-half-9,-20,53,half+9,60])
    roi_z=float(cfg['ROI']['center_mm'][1])
    policy=cfg.get('air_partition_policy','original')
    if policy not in ['original','avoid_magnet_cuts_v1']:raise ValueError(policy)
    column_bottom=12. if policy=='avoid_magnet_cuts_v1' else roi_z-17
    axis_halfwidth=.25 if policy=='avoid_magnet_cuts_v1' else 1.
    column_bounds,roi_bounds=roi_air_boxes_mm(cfg)
    column=box(column_bounds)
    roi=box(roi_bounds)
    axis=box([-axis_halfwidth,-axis_halfwidth,roi_z-17,axis_halfwidth,axis_halfwidth,roi_z+18])
    axis_air=axis-union;axis_air.mat('air_axis');axis_air.maxh=.55*scale*.001
    roi_air=(roi-axis)-union;roi_air.mat('air_roi');roi_air.maxh=.9*scale*.001
    column_air=((column-roi)-axis)-union;column_air.mat('air_column');column_air.maxh=2.*scale*.001
    near_air=(((near-column)-axis) if policy=='avoid_magnet_cuts_v1' else (near-column))-union;near_air.mat('air_near');near_air.maxh=6.*scale*.001
    far_air=outer-near;far_air.mat('air_far');far_air.maxh=extent_mm*.001/3
    shape=Glue([far_air,near_air,column_air,roi_air,axis_air]+solids)
    geo=OCCGeometry(shape);construction=time.perf_counter()-start
    emit('mesh_generation',geometry_s=construction)
    t=time.perf_counter();mesh=ng.Mesh(geo.GenerateMesh(maxh=extent_mm*.001/3,grading=.35,curvaturesafety=1.5))
    meshing=time.perf_counter()-t;t=time.perf_counter()
    volumes={n:float(ng.Integrate(1,mesh,definedon=mesh.Materials(n))) for n in mesh.GetMaterials()}
    errors={n:abs(volumes.get(n,0)/v-1) for n,v in expected.items()}
    if max(errors.values())>1e-7:raise RuntimeError('Material partition volume mismatch '+str(errors))
    total_expected=(2*extent_mm*.001)**3
    total_error=abs(sum(volumes.values())/total_expected-1)
    if total_error>1e-7:raise RuntimeError('Total domain partition mismatch '+str(total_error))
    assert 'outer' in mesh.GetBoundaries()
    return mesh,{'expected_volumes_m3':expected,'measured_volumes_m3':volumes,'maximum_relative_volume_error':max(errors.values()),
      'depth_mm':depth,'extent_mm':extent_mm,'scale':scale,'materials':list(mesh.GetMaterials()),'boundaries':list(mesh.GetBoundaries()),
      'air_partition_policy':policy,'ROI_refinement_box_mm':roi_bounds,'column_refinement_box_mm':column_bounds,'column_bottom_mm':column_bottom,'axis_halfwidth_mm':axis_halfwidth,'total_domain_volume_relative_error':total_error,
      'source_polygons':'config/case3d.json exact original x-z vertices; extrusion y +/- depth/2',
      'timing_s':{'geometry_construction':construction,'mesh_generation':meshing,'mesh_volume_checks':time.perf_counter()-t}}

