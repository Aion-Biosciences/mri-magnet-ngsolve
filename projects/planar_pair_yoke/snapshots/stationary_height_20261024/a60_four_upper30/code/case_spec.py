"""Pure geometry/parameter contract. No NGSolve import, meshing or solving."""
import math,hashlib,json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def read_case():
    return json.loads((ROOT/'config/case.json').read_text(encoding='utf-8'))

def pending_questions(config):
    pending=[]
    g=config['geometry_mm']
    if g['include_main_magnet_gaps'] is None:
        pending.append('Whether equal gaps include the two main magnets')
    elif not g['include_main_magnet_gaps'] and g['inner_neighbor_gap_mm_if_excluding_main'] is None:
        pending.append('Numerical neighbor gap when main-magnet gaps are excluded')
    if config['angles']['mode'] is None:
        pending.append('Magnetization-only rotation or rotation of both square and magnetization')
    if config['ROI']['shape'] is None:
        pending.append('Elliptical or rectangular ROI')
    return pending

def validate_config(config):
    if config['formulation']!='planar_2D_Ay_infinite_depth':
        raise ValueError('Only the authorized planar formulation is prepared')
    pending=pending_questions(config)
    if pending:raise ValueError('Unconfirmed geometry: '+'; '.join(pending))
    if type(config['geometry_mm']['include_main_magnet_gaps']) is not bool:
        raise ValueError('Gap interpretation must be an explicit boolean')
    if config['angles']['mode'] not in ('magnetization_only','body_and_magnetization'):
        raise ValueError('Unknown angle mode')
    if config['ROI']['shape'] not in ('ellipse','rectangle'):
        raise ValueError('Unknown ROI shape')
    if config['ROI']['remove_linear_trend'] is not False:
        raise ValueError('Removing the linear trend is not authorized')
    if config['angles']['symmetry_constraint'] is not None:
        raise ValueError('No angle symmetry constraint is authorized')
    if config['geometry_mm']['inner_count']!=4:
        raise ValueError('Exactly four independent magnets are required')
    for key in ('width_mm','thickness_mm'):
        if not math.isfinite(config['ROI'][key]) or config['ROI'][key]<=0:
            raise ValueError('Positive finite ROI dimensions required')

def require_initial_solve_release(config):
    validate_config(config)
    if config['execution']['initial_solve_released'] is not True:
        raise RuntimeError('Preparation only: the initial solve has not been released')

def angle_tuple(angles):
    result=tuple(float(q) for q in angles)
    if len(result)!=4 or not all(math.isfinite(q) for q in result):
        raise ValueError('Exactly four finite independent angles required')
    return result

def rectangle(x0,z0,x1,z1):
    return [(x0,z0),(x1,z0),(x1,z1),(x0,z1)]

def square(cx,cz,size,angle_deg):
    c=math.cos(math.radians(angle_deg));s=math.sin(math.radians(angle_deg))
    return [(cx+c*x-s*z,cz+s*x+c*z) for x,z in rectangle(-size/2,-size/2,size/2,size/2)]

def interiors_overlap(a,b,tolerance=1e-10):
    # Separating axis test for convex polygons; touching edges are permitted.
    for polygon in (a,b):
        for p,q in zip(polygon,polygon[1:]+polygon[:1]):
            axis=(-(q[1]-p[1]),q[0]-p[0])
            pa=[x*axis[0]+z*axis[1] for x,z in a]
            pb=[x*axis[0]+z*axis[1] for x,z in b]
            if min(max(pa),max(pb))-max(min(pa),min(pb))<=tolerance:return False
    return True

def stage_parameters(theta_deg,stage):
    theta=angle_tuple(theta_deg)
    if stage=='stage1':return (0.,)*4,theta
    if stage=='stage2':return theta,theta
    raise ValueError('Expected stage1 (magnetization) or stage2 (rigid magnets)')

def layout(config,angles_deg=None,shape_angles_deg=None,magnetization_angles_deg=None):
    validate_config(config)
    assert config['geometry_mm']['inner_size']==3. and config['geometry_mm']['inner_center_z']==7.5
    assert config['angles']['mode']=='magnetization_only'
    assert config['ROI']['width_mm']==10. and config['ROI']['thickness_mm']==2.
    assert config['ROI']['center_mm']==[0,18]

    angles=angle_tuple(config['angles']['initial_deg_left_to_right'] if angles_deg is None else angles_deg)
    magnetic=angle_tuple(angles if magnetization_angles_deg is None else magnetization_angles_deg)
    body_angles=angle_tuple(
        (angles if config['angles']['mode']=='body_and_magnetization' else (0.,)*4)
        if shape_angles_deg is None else shape_angles_deg)
    assert body_angles==(0.,)*4, 'Body rotation is not authorized in this case'
    g=config['geometry_mm'];size=g['inner_size']
    left_edge=g['main_left'][2];right_edge=g['main_right'][0];span=right_edge-left_edge
    centers=list(g['inner_centers_x_mm'])
    if centers!=[-49/3,-43/6,43/6,49/3]:raise ValueError('Centers must match the authorized outer-shifted and inner-original placement')
    gap=None;spacing=None
    names=['steel','mag_left','mag_right']+[f'mag_inner_{i}' for i in range(4)]
    polygons=[rectangle(*g[key]) for key in ('yoke','main_left','main_right')]
    for cx,body in zip(centers,body_angles):
        polygons.append(square(cx,g['inner_center_z'],size,body))
    for i,a in enumerate(polygons):
        for j,b in enumerate(polygons[:i]):
            if interiors_overlap(a,b):raise ValueError(f'Overlapping solids: {names[i]}, {names[j]}')
    if any(min(x for x,z in p)<=left_edge or max(x for x,z in p)>=right_edge for p in polygons[3:]):
        raise ValueError('An inner magnet reaches a main magnet boundary')
    solids=[dict(domain=i+3,name=name,vertices_mm=poly)
            for i,(name,poly) in enumerate(zip(names,polygons))]
    return dict(solids=solids,inner_centers_x_mm=centers,inner_center_z_mm=g['inner_center_z'],
        initial_axis_aligned_gap_mm=gap,center_spacing_mm=spacing,
        shape_angles_deg=list(body_angles),magnetization_angles_deg=list(magnetic),
        equal_gap_enforced_after_rotation=False,central_region_is_air=True,redistributed_after_removal=False)

def geometry_signature(config,angles_deg=None,shape_angles_deg=None,magnetization_angles_deg=None):
    plan=layout(config,angles_deg,shape_angles_deg,magnetization_angles_deg)
    # Magnetic angles deliberately do not affect fixed-body mesh identity.
    payload=dict(solids=plan['solids'],numerics=config['numerics'])
    return hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()

def source_directions(angles_deg):
    angles=angle_tuple(angles_deg)
    return {'mag_left':(0.,1.),'mag_right':(0.,-1.),**{
        f'mag_inner_{i}':(math.cos(math.radians(a)),math.sin(math.radians(a)))
        for i,a in enumerate(angles)}}

if __name__=='__main__':
    case=read_case()
    print(json.dumps(dict(status='PREPARATION_ONLY',pending=pending_questions(case),
        mesh_generation_performed=False,FEM_solves_performed=0),indent=2))
