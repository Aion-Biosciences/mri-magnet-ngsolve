"""Authorized40-magnet10degree variant; original source kept separately."""
import json,math,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read_case():return json.loads((ROOT/"config/case.json").read_text())
def rectangle(x0,z0,x1,z1):return [(x0,z0),(x1,z0),(x1,z1),(x0,z1)]
def signed_area(p):return sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(p,p[1:]+p[:1]))/2
def cross(a,b,p):return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])
def clip_convex(p,q):
    out=list(p)
    for a,b in zip(q,q[1:]+q[:1]):
        old=out;out=[]
        if not old:break
        u=old[-1];du=cross(a,b,u)
        for v in old:
            dv=cross(a,b,v);iu=du>=-1e-10;iv=dv>=-1e-10
            if iu!=iv:
                t=du/(du-dv);out.append([u[k]+t*(v[k]-u[k]) for k in range(2)])
            if iv:out.append(v)
            u,du=v,dv
    return out
def point_segment(p,a,b):
    d=[b[k]-a[k] for k in range(2)];t=max(0,min(1,sum((p[k]-a[k])*d[k] for k in range(2))/sum(x*x for x in d)))
    return math.hypot(*[p[k]-a[k]-t*d[k] for k in range(2)])
def polygon_gap(p,q):
    return min([point_segment(v,a,b) for v in p for a,b in zip(q,q[1:]+q[:1])]+[point_segment(v,a,b) for v in q for a,b in zip(p,p[1:]+p[:1])])
def validate_config(c):
    g=c['geometry_mm'];co,si=math.cos(math.radians(10)),math.sin(math.radians(10))
    left=[[-40+co*x-si*z,si*x+co*z] for x,z in [(0,0),(20,0),(20,20),(0,20)]]
    assert c['formulation']=='planar_2D_Ay_infinite_depth' and c['angles']['mode']=='magnetization_only'
    assert g['inner_count']==32 and g['inner_size']==3 and g['A']==80 and g['yoke']==[-40.,-12.,40.,0.]
    assert g['main_left_polygon']==left and g['main_right_polygon']==[[-x,z] for x,z in reversed(left)]
    assert g['main_rotation_deg']==[10.,-10.] and g['main_rotation_pivots_mm']==[[-40.,0.],[40.,0.]]
    assert c['magnet']['main_left_direction_xz']==[-si,co] and c['magnet']['main_right_direction_xz']==[-si,-co]
    assert c['magnet']['main_magnetization_angles_deg']==[100.,260.]
    assert len(g['inner_centers_xz_mm'])==32 and g['removed_original_ids_1based']==[31,32]+list(range(35,43))
    assert sorted(g['inner_original_ids_1based'])==list(range(1,31))+[33,34]
    assert c['symmetry']['full_domain_FEM'] and len(c['symmetry']['pairs'])==16
    assert sorted([p[k] for p in c['symmetry']['pairs'] for k in ['left_index_0based','right_index_0based']])==list(range(32))
    assert c['ROI']['center_mm']==[0.,60.] and c['ROI']['remove_linear_trend'] is True and c['ROI']['objective_type']=='affine_residual_plus_weighted_slope'
def require_initial_solve_release(c):validate_config(c);assert c['execution']['initial_solve_released']
def layout(c,angles_deg=None,**kwargs):
    validate_config(c);g=c['geometry_mm']
    names=['steel','mag_left','mag_right']+[f'mag_inner_{i}' for i in range(32)]
    polys=[g['steel_polygon'],g['main_left_polygon'],g['main_right_polygon']]
    inner=[rectangle(x-1.5,z-1.5,x+1.5,z+1.5) for x,z in g['inner_centers_xz_mm']];polys+=inner
    # Convex primitives are used only for overlap/distance tests. The FEM has
    # one connected steel polygon, without duplicate wedge material or gap.
    primitives=[('yoke',rectangle(*g['yoke'])),('wedge_left',g['steel_wedge_left']),('wedge_right',g['steel_wedge_right']),('mag_left',polys[1]),('mag_right',polys[2])]+list(zip(names[3:],inner))
    gaps=[];pairs_checked=0
    for i,(n,p) in enumerate(primitives):
        assert signed_area(p)>0
        for m,q in primitives[:i]:
            pairs_checked+=1;intersection=clip_convex(p,q)
            a=abs(signed_area(intersection)) if len(intersection)>2 else 0.
            assert a<1e-8,(n,m,'interior overlap mm2',a)
            if n.startswith('mag_inner'):gaps.append(dict(a=n,b=m,distance_mm=polygon_gap(p,q)))
    assert min(q['distance_mm'] for q in gaps)>0.78
    assert abs(signed_area(polys[0])-g['steel_total_area_mm2'])<1e-9
    assert all(abs(signed_area(p)-400)<1e-9 for p in polys[1:3])
    # Exact shared endpoints ensure the FEM common-edge builder assigns both
    # materials to a single face; wedges and yoke have one material domain.
    steel_edges=list(zip(polys[0],polys[0][1:]+polys[0][:1]))
    bottom_edges=[(polys[1][0],polys[1][1]),(polys[2][2],polys[2][3])]
    assert all((b,a) in steel_edges for a,b in bottom_edges)
    return dict(solids=[dict(domain=i+3,name=n,vertices_mm=p) for i,(n,p) in enumerate(zip(names,polys))],gaps=gaps,minimum_inner_clearance_mm=min(q['distance_mm'] for q in gaps),shape_angles_deg=[0]*32,magnetization_angles_deg=angles_deg or c['angles']['magnetization_angles_deg_initial'],main_body_angles_deg=[10,-10],main_magnetization_angles_deg=[100,260],convex_pair_checks=pairs_checked,steel_connected_single_domain=True,shared_main_steel_edges_mm=bottom_edges,steel_area_mm2=signed_area(polys[0]))
def geometry_signature(c,**kw):return hashlib.sha256(json.dumps(layout(c)['solids'],sort_keys=True).encode()).hexdigest()
