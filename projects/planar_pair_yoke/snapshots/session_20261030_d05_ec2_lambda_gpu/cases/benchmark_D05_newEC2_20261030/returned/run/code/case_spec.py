import json,math,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read_case():return json.loads((ROOT/'config/case.json').read_text(encoding='utf8'))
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
    g=c['geometry_mm'];assert c['formulation']=='3D_H1_scalar_potential_full_domain'
    assert g['inner_count']==18 and len(c['symmetry']['pairs'])==9
    assert g['main_width_mm']==20 and g['main_height_mm']==20
    assert c['ROI']['center_mm']==[0.,35.] and c['mean_floor_rule']['fixed_floor_T']==.028
    assert c['execution']['stage2_authorized']
def require_initial_solve_release(c):validate_config(c);assert c['execution']['initial_solve_released']
def physical(x,c=None):
    c=read_case() if c is None else c; a=[0.]*c['geometry_mm']['inner_count']
    for t,p in zip(x,c['symmetry']['pairs']):a[p['left_index_0based']]=-float(t);a[p['right_index_0based']]=float(t)
    return a
def reduced(g,c=None):
    c=read_case() if c is None else c
    return [g[p['right_index_0based']]-g[p['left_index_0based']] for p in c['symmetry']['pairs']]
def solids(c,angles_deg):
    g=c['geometry_mm'];inn=[]
    for (x,z),size,angle in zip(g['inner_centers_xz_mm'],g['inner_sizes_mm'],angles_deg):
        a=math.radians(angle);cs,sn=math.cos(a),math.sin(a)
        inn.append([[x+cs*u-sn*v,z+sn*u+cs*v] for u,v in rectangle(-size/2,-size/2,size/2,size/2)])
    return [g['steel_polygon'],g['main_left_polygon'],g['main_right_polygon']]+inn
def signed_gap(p,q):
    # Negative SAT penetration for overlap; exact Euclidean boundary distance otherwise.
    overlap=float('inf');separated=False
    for poly in (p,q):
        for a,b in zip(poly,poly[1:]+poly[:1]):
            n=[-(b[1]-a[1]),b[0]-a[0]];ln=math.hypot(*n);n=[v/ln for v in n]
            u=[sum(x*y for x,y in zip(v,n)) for v in p];v=[sum(x*y for x,y in zip(v,n)) for v in q]
            ov=min(max(u),max(v))-max(min(u),min(v))
            if ov<0:separated=True
            overlap=min(overlap,ov)
    return polygon_gap(p,q) if separated else -max(0.,overlap)
def gap_records(c,angles_deg):
    ps=solids(c,angles_deg);names=['steel','mag_left','mag_right']+[f'M{i+1}' for i in range(len(angles_deg))]
    return [dict(a=names[i],b=names[j],distance_mm=signed_gap(ps[i],ps[j])) for i in range(3,len(ps)) for j in range(i)]
def layout(c,angles_deg=None,**kwargs):
    validate_config(c);g=c['geometry_mm'];theta=c['angles']['initial_deg_left_to_right'] if angles_deg is None else list(angles_deg)
    assert len(theta)==18 and all(math.isfinite(t) for t in theta)
    for p in c['symmetry']['pairs']:assert abs(math.remainder(theta[p['left_index_0based']]+theta[p['right_index_0based']],360))<1e-8
    ps=solids(c,theta);gaps=gap_records(c,theta);minimum=min(r['distance_mm'] for r in gaps)
    if minimum<c['geometry_constraints']['minimum_noncontact_gap_mm']-1e-8:raise ValueError('Polygon gap rejected before FEM: '+str(minimum))
    assert abs(signed_area(ps[0])-g['steel_total_area_mm2'])<1e-9
    assert all(abs(signed_area(p)-400)<1e-9 for p in ps[1:3])
    names=['steel','mag_left','mag_right']+[f'mag_inner_{i}' for i in range(18)]
    return dict(solids=[dict(domain=i+3,name=n,vertices_mm=p) for i,(n,p) in enumerate(zip(names,ps))],gaps=gaps,minimum_inner_clearance_mm=minimum,geometry_fixed=False,shape_angles_deg=theta,magnetization_angles_deg=theta)
def geometry_signature(c,angles_deg=None,**kwargs):return hashlib.sha256(json.dumps(layout(c,angles_deg)['solids'],sort_keys=True).encode()).hexdigest()
