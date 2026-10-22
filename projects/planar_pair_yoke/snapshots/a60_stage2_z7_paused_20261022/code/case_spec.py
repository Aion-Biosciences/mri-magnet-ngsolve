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

def layout(config,angles_deg=None):
    g=config['geometry_mm'];theta=canonical_degrees(config['angles']['initial_deg_left_to_right'] if angles_deg is None else angles_deg)
    if config['angles']['mode']!='body_and_magnetization':raise ValueError('Coupled body/magnetization rotation required')
    if g['inner_centers_x_mm']!=[-46/3,-43/6,43/6,46/3] or g['inner_center_z']!=7.:raise ValueError('Centers must stay fixed')
    if g['inner_sizes_mm']!=[5.,3.,3.,5.]:raise ValueError('Sizes fixed at 5/3/3/5 mm')
    if config['strengths']['inner_fixed']!=[1.]*4:raise ValueError('All source multipliers fixed at 1')
    if g['yoke']!=[-30.,-5.,30.,0.] or g['main_left']!=[-30.,0.,-20.,10.] or g['main_right']!=[20.,0.,30.,10.]:raise ValueError('Main geometry changed')
    if config['ROI']['center_mm']!=[0.,18.] or config['ROI']['width_mm']!=10. or config['ROI']['thickness_mm']!=2.:raise ValueError('Fixed ROI changed')
    if config['ROI']['remove_linear_trend'] is not False:raise ValueError('No detrending')
    names=['steel','mag_left','mag_right']+[f'mag_inner_{i}' for i in range(4)]
    polygons=[rectangle(*g[k]) for k in ('yoke','main_left','main_right')]
    polygons += [square(x,g['inner_center_z'],size,angle) for x,size,angle in zip(g['inner_centers_x_mm'],g['inner_sizes_mm'],theta)]
    for i,poly in enumerate(polygons):
        for j,other in enumerate(polygons[:i]):
            if interiors_overlap(poly,other):raise ValueError(f'Interference: {names[j]} and {names[i]}')
    return {'solids':[{'domain':i+3,'name':name,'vertices_mm':poly} for i,(name,poly) in enumerate(zip(names,polygons))],
            'shape_angles_deg':theta,'magnetization_angles_deg':theta,'inner_centers_x_mm':g['inner_centers_x_mm'],
            'inner_sizes_mm':g['inner_sizes_mm'],'central_region_is_air':True}

def geometry_signature(config,angles_deg=None):
    payload={'solids':layout(config,angles_deg)['solids'],'numerics':config['numerics']}
    return hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()

def all_angle_clearances(config):
    g=config['geometry_mm'];centers=[(x,g['inner_center_z']) for x in g['inner_centers_x_mm']];radii=[s/math.sqrt(2) for s in g['inner_sizes_mm']]
    fixed=[];moving=[]
    for i,((x,z),radius) in enumerate(zip(centers,radii)):
        for name in ('yoke','main_left','main_right'):
            x0,z0,x1,z1=g[name];dx=max(x0-x,0.,x-x1);dz=max(z0-z,0.,z-z1)
            gap=math.hypot(dx,dz)-radius
            fixed.append({'inner':i+1,'fixed':name,'all_angle_clearance_lower_bound_mm':gap})
        for j in range(i):
            gap=math.dist(centers[i],centers[j])-radii[i]-radii[j]
            moving.append({'pair':[j+1,i+1],'all_independent_angles_clearance_lower_bound_mm':gap})
    minimum=min([q['all_angle_clearance_lower_bound_mm'] for q in fixed]+[q['all_independent_angles_clearance_lower_bound_mm'] for q in moving])
    if minimum<=0:raise ValueError('Bounding-circle proof inconclusive or collision possible; do not translate magnets')
    return {'passed':True,'method':'Each square is contained in its radius side/sqrt(2) disk. Positive disk-to-rectangle and disk-to-disk distances certify noncontact for every independent angle in 0..360 deg.',
            'range_deg':[0,360],'fixed_pairs':fixed,'moving_pairs':moving,'minimum_mm':minimum,'manufacturing_tolerance_assessed':False}
