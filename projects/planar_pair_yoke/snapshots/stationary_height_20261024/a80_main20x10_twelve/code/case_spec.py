"""Exact authorized twelve-magnet fixed-body contract; pure geometry."""
import json,math,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read_case():return json.loads((ROOT/'config/case.json').read_text())
def rectangle(x0,z0,x1,z1):return [(x0,z0),(x1,z0),(x1,z1),(x0,z1)]
def validate_config(c):
    assert c['formulation']=='planar_2D_Ay_infinite_depth'
    assert c['angles']['mode']=='magnetization_only'
    assert c['geometry_mm']['inner_count']==12 and c['geometry_mm']['inner_size']==3
    assert c['geometry_mm']['A']==80 and c['geometry_mm']['yoke']==[-40.,-5.,40.,0.]
    assert c['geometry_mm']['main_left']==[-40.,0.,-20.,10.] and c['geometry_mm']['main_right']==[20.,0.,40.,10.]
    assert c['angles']['symmetry_constraint'] is None
    assert c['ROI']['remove_linear_trend'] is False
    expected=[[-49/3,7.5],[-43/6,7.5],[43/6,7.5],[49/3,7.5],[-11.75,7.5],[11.75,7.5],[-49/3,3.],[49/3,3.],[-11.75,3.],[-43/6,3.],[43/6,3.],[11.75,3.]]
    assert c['geometry_mm']['inner_centers_xz_mm']==expected

def require_initial_solve_release(c):validate_config(c);assert c['execution']['initial_solve_released']
def layout(c,angles_deg=None,**kwargs):
    validate_config(c);g=c['geometry_mm'];names=['steel','mag_left','mag_right']+[f'mag_inner_{i}' for i in range(12)]
    polys=[rectangle(*g[k]) for k in ['yoke','main_left','main_right']]
    polys += [rectangle(x-1.5,z-1.5,x+1.5,z+1.5) for x,z in g['inner_centers_xz_mm']]
    gaps=[]
    for i,a in enumerate(polys):
        for j,b in enumerate(polys[:i]):
            ax=[p[0] for p in a];az=[p[1] for p in a];bx=[p[0] for p in b];bz=[p[1] for p in b]
            ox=min(max(ax),max(bx))-max(min(ax),min(bx));oz=min(max(az),max(bz))-max(min(az),min(bz))
            assert not (ox>1e-10 and oz>1e-10),(names[i],names[j],'overlap')
            gap=math.hypot(max(0,-ox),max(0,-oz))
            if i>=3:gaps.append(dict(a=names[i],b=names[j],distance_mm=gap))
    assert min(q['distance_mm'] for q in gaps)>=1.5-1e-10
    return dict(solids=[dict(domain=i+3,name=n,vertices_mm=p) for i,(n,p) in enumerate(zip(names,polys))],gaps=gaps,minimum_inner_clearance_mm=min(q['distance_mm'] for q in gaps),shape_angles_deg=[0]*12,magnetization_angles_deg=angles_deg or c['angles']['magnetization_angles_deg_initial'])
def geometry_signature(c,**kw):return hashlib.sha256(json.dumps(layout(c)['solids'],sort_keys=True).encode()).hexdigest()
