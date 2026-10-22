"""Stage2: four square bodies and their magnetizations rotate together."""
import hashlib,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def read_case():
    return json.loads((ROOT/'config/case.json').read_text(encoding='utf-8'))

def rectangle(x0,z0,x1,z1):
    return [(x0,z0),(x1,z0),(x1,z1),(x0,z1)]

def square(cx,cz,size,theta_deg):
    angle=math.radians(theta_deg);c,s=math.cos(angle),math.sin(angle)
    return [(cx+c*x-s*z,cz+s*x+c*z) for x,z in rectangle(-size/2,-size/2,size/2,size/2)]

def interiors_overlap(a,b,tolerance=1e-10):
    for polygon in (a,b):
        for p,q in zip(polygon,polygon[1:]+polygon[:1]):
            axis=(-(q[1]-p[1]),q[0]-p[0])
            pa=[x*axis[0]+z*axis[1] for x,z in a];pb=[x*axis[0]+z*axis[1] for x,z in b]
            if min(max(pa),max(pb))-max(min(pa),min(pb))<=tolerance:return False
    return True

def canonical_degrees(angles):
    angles=[float(a) for a in angles]
    if len(angles)!=4 or not all(math.isfinite(a) for a in angles):raise ValueError('Four finite angles required')
    return [(a+180.)%360.-180. for a in angles]

def require_initial_solve_release(config):
    if config['execution']['initial_solve_released'] is not True:raise RuntimeError('Initial evaluation not released')

def layout(config,angles_deg=None,heights_mm=None):
    g=config['geometry_mm'];theta=canonical_degrees(config['angles']['initial_deg_left_to_right'] if angles_deg is None else angles_deg)
    if config['angles']['mode']!='body_and_magnetization':raise ValueError('Coupled body/magnetization rotation required')
    if g['inner_centers_x_mm']!=[-46/3,-43/6,43/6,46/3]:raise ValueError('Horizontal centers must stay fixed')
    heights=list(g['initial_centers_z_mm'] if heights_mm is None else heights_mm)
    if len(heights)!=4 or not all(math.isfinite(z) and 3.-1e-10<=z<=7.+1e-10 for z in heights):raise ValueError('Physical heights must lie in [3,7] mm')
    if g['inner_sizes_mm']!=[5.,3.,3.,5.]:raise ValueError('Sizes fixed at 5/3/3/5 mm')
    if config['strengths']['inner_fixed']!=[1.]*4:raise ValueError('All source multipliers fixed at 1')
    if g['yoke']!=[-30.,-5.,30.,0.] or g['main_left']!=[-30.,0.,-20.,10.] or g['main_right']!=[20.,0.,30.,10.]:raise ValueError('Main geometry changed')
    if config['ROI']['center_mm']!=[0.,18.] or config['ROI']['width_mm']!=10. or config['ROI']['thickness_mm']!=2.:raise ValueError('Fixed ROI changed')
    if config['ROI']['remove_linear_trend'] is not False:raise ValueError('No detrending')
    names=['steel','mag_left','mag_right']+[f'mag_inner_{i}' for i in range(4)]
    polygons=[rectangle(*g[k]) for k in ('yoke','main_left','main_right')]
    polygons += [square(x,z,size,angle) for x,z,size,angle in zip(g['inner_centers_x_mm'],heights,g['inner_sizes_mm'],theta)]
    actual_yoke_gaps=[min(p[1] for p in poly) for poly in polygons[3:]]
    if min(actual_yoke_gaps)<config['design']['yoke_clearance_mm']-1e-9:raise ValueError('Actual rotated polygon violates positive yoke clearance: '+str(actual_yoke_gaps))
    for i,poly in enumerate(polygons):
        for j,other in enumerate(polygons[:i]):
            if interiors_overlap(poly,other):raise ValueError(f'Interference: {names[j]} and {names[i]}')
    return {'solids':[{'domain':i+3,'name':name,'vertices_mm':poly} for i,(name,poly) in enumerate(zip(names,polygons))],
            'shape_angles_deg':theta,'magnetization_angles_deg':theta,'inner_centers_x_mm':g['inner_centers_x_mm'],
            'inner_sizes_mm':g['inner_sizes_mm'],'inner_centers_z_mm':heights,'actual_yoke_gaps_mm':actual_yoke_gaps,'central_region_is_air':True}

def geometry_signature(config,angles_deg=None,heights_mm=None):
    payload={'solids':layout(config,angles_deg,heights_mm)['solids'],'numerics':config['numerics']}
    return hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()

def all_angle_clearances(config):
    g=config['geometry_mm'];xs=g['inner_centers_x_mm'];radii=[s/math.sqrt(2) for s in g['inner_sizes_mm']]
    # Horizontal envelope separations apply for ANY independent heights.
    main=[20-abs(x)-r for x,r in zip(xs,radii)]
    pairs=[{'pair':[j+1,i+1],'lower_bound_mm':abs(xs[i]-xs[j])-radii[i]-radii[j]} for i in range(4) for j in range(i)]
    roi=[17-7-r for r in radii];unconstrained_yoke=[3-r for r in radii]
    assert min(main)>0 and min(roi)>0 and min(q['lower_bound_mm'] for q in pairs)>0
    return dict(passed_for_main_pairs_ROI=True,all_angles_deg=[0,360],independent_heights_mm=[3,7],main_lower_bounds_mm=main,moving_pair_bounds=pairs,ROI_lower_bounds_mm=roi,unconstrained_yoke_disk_bounds_mm=unconstrained_yoke,yoke_requires_actual_angle_dependent_constraint=True,enforced_yoke_clearance_mm=config['design']['yoke_clearance_mm'],no_blanket_outer_height_cutoff=True,manufacturing_tolerance_assessed=False)
