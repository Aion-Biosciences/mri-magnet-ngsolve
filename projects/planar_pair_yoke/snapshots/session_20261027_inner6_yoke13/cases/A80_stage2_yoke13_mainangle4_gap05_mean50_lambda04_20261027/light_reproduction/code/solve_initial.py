"""A80 main20x20 yoke12 and forty fixed inner3mm magnet geometry. No optimizer or parameter sweep."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
import json,time,ctypes,datetime,traceback,argparse,hashlib
from pathlib import Path
import numpy as np
import ngsolve as ng
from netgen.geom2d import SplineGeometry
from material_law import SteelLaw,steel_statistics,MU0
from case_spec import read_case,layout,require_initial_solve_release,geometry_signature
from roi_evaluation import quadrature,metrics_from_vectors
from native_backend import PointLocationCache

ROOT=Path(__file__).resolve().parents[1]
ng.SetNumThreads(int(os.environ.get('NGS_THREADS','24')))
if os.name=='nt':
    ctypes.windll.kernel32.GetCurrentProcess.restype=ctypes.c_void_p
    ctypes.windll.kernel32.SetPriorityClass.argtypes=[ctypes.c_void_p,ctypes.c_ulong]
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),0x4000)
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def emit(event,**values):
    row=dict(utc=utc(),event=event,**values)
    line=json.dumps(row);print(line,flush=True)
    with (ROOT/'logs/solve.log').open('a',encoding='utf-8') as f:f.write(line+'\n')
def B(u):
    d=ng.grad(u);return ng.CoefficientFunction((-d[1],d[0]))

def geometry(config,plan,L,h):
    geo=SplineGeometry();points={}
    def point(p):
        p=tuple(round(float(q),13) for q in p)
        if p not in points:points[p]=geo.AppendPoint(*p)
        return points[p]
    def line(a,b,left,right,bc,maxh=None):
        options=dict(leftdomain=left,rightdomain=right,bc=bc)
        if maxh is not None:options['maxh']=maxh
        geo.Append(['line',point(a),point(b)],**options)
    def box(x0,z0,x1,z1,left,right,bc,maxh=None):
        p=[(x0,z0),(x1,z0),(x1,z1),(x0,z1)]
        for a,b in zip(p,p[1:]+p[:1]):line(a,b,left,right,bc,maxh)
    box(-L,-L,L,L,1,0,'outer')
    near_width=config['numerics']['near_air_half_width_mm']*.001
    box(-near_width,-.025,near_width,config['numerics']['near_air_top_mm']*.001,2,1,'near_air',.003*h)
    vertices=[tuple(p) for solid in plan['solids'] for p in solid['vertices_mm']]
    edges={}
    # Split collinear shared yoke/main-magnet edges; rotated squares use the
    # same polygon path. All solids were checked for interior intersections.
    for solid in plan['solids']:
        poly=[tuple(p) for p in solid['vertices_mm']]
        for a,b in zip(poly,poly[1:]+poly[:1]):
            d=np.asarray(b)-a;den=float(d@d)
            candidates=[]
            for v in vertices:
                w=np.asarray(v)-a;t=float(w@d/den)
                cross=float(d[0]*w[1]-d[1]*w[0])
                if abs(cross)<1e-9 and -1e-12<=t<=1+1e-12:candidates.append((t,v))
            split=sorted(set(candidates))
            for (_,aa),(_,bb) in zip(split,split[1:]):
                if aa==bb:continue
                key=tuple(sorted((aa,bb)))
                if key in edges:
                    previous=edges[key]
                    assert previous[0]==bb and previous[1]==aa and previous[3]==2
                    previous[3]=solid['domain']
                else:edges[key]=[aa,bb,solid['domain'],2]
    for a,b,left,right in edges.values():
        line(tuple(q*.001 for q in a),tuple(q*.001 for q in b),left,right,'interface',.00045*h)
    geo.SetMaterial(1,'air_far');geo.SetDomainMaxH(1,.025*h)
    geo.SetMaterial(2,'air_near');geo.SetDomainMaxH(2,.0012*h)
    for solid in plan['solids']:
        geo.SetMaterial(solid['domain'],solid['name'])
        geo.SetDomainMaxH(solid['domain'],(.00065 if solid['name']=='steel' else .0008)*h)
    # Source-free local strip resolves stationary-point derivatives without changing materials.
    local_domain=max(s['domain'] for s in plan['solids'])+1
    lo,hi=config['numerics']['local_air_strip_z_mm'];box(-.009,lo*.001,.009,hi*.001,local_domain,2,'derivative_refinement',.00022*h)
    geo.SetMaterial(local_domain,'air_local');geo.SetDomainMaxH(local_domain,.00022*h)
    mesh=ng.Mesh(geo.GenerateMesh(maxh=.025*h))
    areas={name:float(ng.Integrate(1,mesh,definedon=mesh.Materials(name))) for name in mesh.GetMaterials()}
    expected={'steel':config['geometry_mm']['steel_total_area_mm2']*1e-6,'mag_left':config['geometry_mm']['main_width_mm']*config['geometry_mm']['main_height_mm']*1e-6,'mag_right':config['geometry_mm']['main_width_mm']*config['geometry_mm']['main_height_mm']*1e-6,
              **{f'mag_inner_{i}':size**2*1e-6 for i,size in enumerate(config['geometry_mm']['inner_sizes_mm'])}}
    for name,area in expected.items():assert abs(areas[name]-area)<1e-12,(name,areas[name],area)
    integrated=sum(areas.values());expected_total=4*L*L
    if abs(integrated-expected_total)>=1e-12:
        # Preserve the same area tolerance, but avoid serial integration-sum
        # roundoff for the much larger far-air region. All boundaries here
        # are straight segments; verify a conforming 2D triangle area sum.
        import math
        assert mesh.dim==2
        points=np.asarray([v.point for v in mesh.vertices],dtype=float)
        cells=np.asarray([[v.nr for v in e.vertices] for e in mesh.Elements(ng.VOL)])
        assert cells.ndim==2 and cells.shape[1]==3
        a=points[cells[:,1]]-points[cells[:,0]];b=points[cells[:,2]]-points[cells[:,0]]
        geometric=math.fsum((abs(a[:,0]*b[:,1]-a[:,1]*b[:,0])/2).tolist())
        audit=dict(L_m=L,integrated_area_m2=integrated,expected_area_m2=expected_total,
            integration_error_m2=integrated-expected_total,geometric_fsum_area_m2=geometric,
            geometric_error_m2=geometric-expected_total,unchanged_absolute_tolerance_m2=1e-12,
            straight_triangles_only=True,passed=abs(geometric-expected_total)<1e-12)
        with (ROOT/'logs/geometry_area_audits.jsonl').open('a') as f:f.write(json.dumps(audit)+'\n')
        print(json.dumps(dict(event='geometry_area_audit',**audit)),flush=True)
        assert audit['passed'],audit
    return mesh,areas

def magnetic_source(mesh,config,angles_deg):
    hc=config['magnet']['Hc_A_m']
    parameters=[ng.Parameter(float(np.deg2rad(a))) for a in angles_deg]
    sx={'mag_left':hc*config['magnet']['main_left_direction_xz'][0],'mag_right':hc*config['magnet']['main_right_direction_xz'][0],**{f'mag_inner_{i}':hc*ng.cos(a) for i,a in enumerate(parameters)}}
    sz={'mag_left':hc*config['magnet']['main_left_direction_xz'][1],'mag_right':hc*config['magnet']['main_right_direction_xz'][1],
        **{f'mag_inner_{i}':hc*ng.sin(a) for i,a in enumerate(parameters)}}
    return parameters,mesh.MaterialCF(sx,default=0),mesh.MaterialCF(sz,default=0)

class FieldEvaluator:
    def __init__(self,mesh,field,revision):
        self.mesh=mesh;self.field_cf=field;self.revision=revision
        self.locations=PointLocationCache(max_bytes=128*1024**2)
    def field(self,x,z):
        return self.locations.evaluate(self.field_cf,self.mesh,(x,z),self.revision,.001)
    def replace_geometry(self,mesh,field,revision):
        self.locations.clear() # Mandatory after remeshing/deformation.
        self.mesh=mesh;self.field_cf=field;self.revision=revision

if __name__=='__main__':
    raise SystemExit('Use prepare_initial.py for the authorized new mesh and cold condition')
