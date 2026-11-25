"""Exact OCC cylinders and one continuous yoke; curved tetrahedral discretization."""
import time
import numpy as np
import ngsolve as ng
from netgen.occ import Pnt,Vec,Segment,Wire,Face,Box,Cylinder,Glue,OCCGeometry,ArcOfCircle

def box(v):return Box(Pnt(*(np.array(v[:3])*.001)),Pnt(*(np.array(v[3:])*.001)))
def polygon_area(v):
    v=np.asarray(v);return abs(np.sum(v[:,0]*np.roll(v[:,1],-1)-v[:,1]*np.roll(v[:,0],-1)))/2
def polygon_face(points):
    p=[Pnt(*q) for q in points];return Face(Wire([Segment(q,p[(i+1)%len(p)]) for i,q in enumerate(p)]))
def solid(d):
    if d['kind']=='union':
        parts=[solid(v) for v in d['parts']];obj=parts[0]
        for part in parts[1:]:obj=obj+part
        return obj
    lo,hi=d['y_interval_mm']
    if d['kind']=='arc_support':
        R,T,a,side=d['radius_mm'],d['thickness_mm'],d['alpha_rad'],d['side'];beta=np.arcsin(T/R)
        def p(x,z):return Pnt((d['pivot_x_mm']+side*x)*.001,lo*.001,z*.001)
        P=p(0,0);E=p(R*np.cos(a),-R*np.sin(a));M=p(R*np.cos((a+beta)/2),-R*np.sin((a+beta)/2));B=p(R*np.cos(beta),-T);C=p(0,-T)
        return Face(Wire([Segment(P,E),ArcOfCircle(E,M,B),Segment(B,C),Segment(C,P)])).Extrude(Vec(0,(hi-lo)*.001,0))
    if d['kind']=='cylinder':
        x,z=d['center_xz_mm'];return Cylinder(Pnt(x*.001,lo*.001,z*.001),Vec(0,1,0),d['radius_mm']*.001,(hi-lo)*.001)
    return polygon_face([[x*.001,lo*.001,z*.001] for x,z in d['vertices_mm']]).Extrude(Vec(0,(hi-lo)*.001,0))

def expected_volume(d):
    if d['kind']=='union':return sum(expected_volume(p) for p in d['parts'])
    if d['kind']=='arc_support':
        R,T,a=d['radius_mm'],d['thickness_mm'],d['alpha_rad']
        return .5*(T*np.sqrt(R*R-T*T)+R*R*np.arcsin(T/R)-R*R*a)*np.diff(d['y_interval_mm'])[0]*1e-9
    area=np.pi*d['radius_mm']**2 if d['kind']=='cylinder' else polygon_area(d['vertices_mm'])
    return area*np.diff(d['y_interval_mm'])[0]*1e-9

def cad(cfg):
    objects={d['name']:solid(d) for d in cfg['layout']['solids']};expected={}
    for d in cfg['layout']['solids']:
        expected[d['name']]=expected_volume(d)
    assert len(objects['steel'].solids)==1
    errs={n:abs(objects[n].mass/v-1) for n,v in expected.items()};assert max(errs.values())<1e-9
    # Exact CAD intersections and distance queries, with only intended outer/steel contacts excluded.
    gaps=[];contacts=[];names=list(objects)
    for i,a in enumerate(names):
        for b in names[i+1:]:
            inter=objects[a]*objects[b];vol=sum(s.mass for s in inter.solids)
            assert abs(vol)<1e-14,(a,b,'overlap',vol)
            distance=objects[a].Distance(objects[b])*1000
            row=dict(a=a,b=b,distance_mm=float(distance))
            if a=='steel' and b.startswith('outer'):
                assert distance<1e-6
                contacts.append(row)
            else:
                assert distance>=.5-1e-7,(a,b,distance)
                gaps.append(row)
    return objects,expected,dict(cad_relative_volume_errors=errs,one_connected_yoke=True,no_positive_volume_overlap=True,
        intended_contacts=contacts,minimum_noncontact_gap_mm=min(r['distance_mm'] for r in gaps),
        closest_pairs=sorted(gaps,key=lambda r:r['distance_mm'])[:15],remaining_yoke_mm=cfg['geometry_contract']['outer_remaining_steel_mm'])

def make_geometry(cfg,extent_mm=160.,scale=1.,emit=lambda *a,**k:None,curve_order=7):
    start=time.perf_counter();objects,expected,checks=cad(cfg);solids=[]
    for n,obj in objects.items():
        obj.mat(n);obj.faces.name='interface';obj.maxh=(3. if n=='steel' else 2.4)*scale*.001
        obj.faces.maxh=(1.0 if n.startswith('small') or n.startswith('inner3_') else 2.0)*scale*.001
        solids.append(obj)
    union=solids[0]
    for obj in solids[1:]:union=union+obj
    outer=box([-extent_mm]*3+[extent_mm]*3);outer.faces.name='outer'
    near=box([-65,-45,-20,65,45,65]);z=cfg['ROI']['center_xyz_mm'][2]
    column=box([-11,-10,24,11,10,z+18]);roi=box([-8,-8,z-2.5,8,8,z+2.5])
    axis=box([-1,-1,24,1,1,z+18])
    specs=[('air_far',outer-near,extent_mm/3),('air_near',(near-column)-union,6.),
        ('air_column',(column-roi)-axis,2.),('air_roi',roi-axis,.9),('air_axis',axis,.55)]
    air=[]
    for name,obj,h in specs:obj.mat(name);obj.maxh=h*scale*.001;air.append(obj)
    geo=OCCGeometry(Glue(air+solids));construction=time.perf_counter()-start
    emit('mesh_generation',geometry_s=construction)
    t=time.perf_counter();mesh=ng.Mesh(geo.GenerateMesh(maxh=extent_mm*.001/3,grading=.35,curvaturesafety=2.))
    mesh.Curve(curve_order);meshing=time.perf_counter()-t
    volumes={n:float(ng.Integrate(1,mesh,definedon=mesh.Materials(n),order=22)) for n in mesh.GetMaterials()}
    errors={n:abs(volumes[n]/v-1) for n,v in expected.items()};total=abs(sum(volumes.values())/(2*extent_mm*.001)**3-1)
    assert max(errors.values())<1e-7,errors
    assert total<1e-7,total
    return mesh,dict(**checks,expected_volumes_m3=expected,measured_volumes_m3=volumes,maximum_relative_volume_error=max(errors.values()),
        total_domain_volume_relative_error=total,curve_order=curve_order,extent_mm=extent_mm,scale=scale,elements=mesh.ne,
        timing_s=dict(geometry_construction=construction,mesh_generation=meshing))
