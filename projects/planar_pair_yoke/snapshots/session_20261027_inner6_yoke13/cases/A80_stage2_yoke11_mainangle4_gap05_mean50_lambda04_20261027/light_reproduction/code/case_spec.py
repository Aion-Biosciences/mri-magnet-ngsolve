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
    g=c['geometry_mm'];assert c['formulation']=='planar_2D_Ay_infinite_depth'
    assert g['inner_count']==6 and sorted(g['inner_sizes_mm'])==[3,3,5,5,5,5]
    assert g['yoke']==[-40.,-g['yoke_thickness_mm'],40.,0.] and sorted([g['main_width_mm'],g['main_height_mm']])==[10,20]
    assert c['ROI']['center_mm']==[0.,35.] and c['ROI']['width_mm']==15 and c['ROI']['thickness_mm']==3
    assert 0<=c['ROI']['slope_weight']<=1 and c['mean_floor_rule']['type']=='fixed_absolute' and c['mean_floor_rule']['fixed_floor_T']==.05
    assert len(c['symmetry']['pairs'])==3
    assert c['execution']['geometry_confirmed']
def require_initial_solve_release(c):validate_config(c);assert c['execution']['initial_solve_released']
def layout(c,angles_deg=None,**kwargs):
    validate_config(c);g=c['geometry_mm']
    names=['steel','mag_left','mag_right']+[f'mag_inner_{i}' for i in range(6)]
    theta=c['angles']['initial_deg_left_to_right'] if angles_deg is None else list(angles_deg)
    assert len(theta)==6 and all(math.isfinite(a) for a in theta)
    assert max(abs(math.sin(math.radians(theta[i]+theta[5-i]))) for i in range(3))<1e-10
    inn=[]
    for (x,z),size,angle in zip(g['inner_centers_xz_mm'],g['inner_sizes_mm'],theta):
        a=math.radians(angle);cs,sn=math.cos(a),math.sin(a)
        inn.append([[x+cs*u-sn*v,z+sn*u+cs*v] for u,v in rectangle(-size/2,-size/2,size/2,size/2)])
    polys=[g['steel_polygon'],g['main_left_polygon'],g['main_right_polygon']]+inn
    assert len(polys[0])==6 and max(v[1] for v in polys[0])==0 and min(v[1] for v in polys[0])==-g['yoke_thickness_mm']
    gaps=[]
    for i,(n,p) in enumerate(zip(names,polys)):
        assert signed_area(p)>0
        for m,q in list(zip(names,polys))[:i]:
            intersection=clip_convex(p,q);a=abs(signed_area(intersection)) if len(intersection)>2 else 0
            assert a<1e-8,(n,m,a)
            if n.startswith('mag_inner'):gaps.append(dict(a=n,b=m,distance_mm=polygon_gap(p,q)))
    assert min(q['distance_mm'] for q in gaps)>=.5-1e-8, gaps
    assert abs(signed_area(polys[0])-g['steel_total_area_mm2'])<1e-9
    assert all(abs(signed_area(p)-200)<1e-9 for p in polys[1:3])
    return dict(solids=[dict(domain=i+3,name=n,vertices_mm=p) for i,(n,p) in enumerate(zip(names,polys))],gaps=gaps,minimum_inner_clearance_mm=min(q['distance_mm'] for q in gaps),geometry_fixed=False,shape_angles_deg=theta,magnetization_angles_deg=theta)

def geometry_signature(c,angles_deg=None,**kwargs):return hashlib.sha256(json.dumps(layout(c,angles_deg)['solids'],sort_keys=True).encode()).hexdigest()
