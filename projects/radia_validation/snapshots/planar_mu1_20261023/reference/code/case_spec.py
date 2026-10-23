"""Exact polygons and distances gate every twelve-variable FEM candidate."""
import hashlib,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read_case():return json.loads((ROOT/'config/case.json').read_text(encoding='utf-8'))
def rectangle(x0,z0,x1,z1):return [(x0,z0),(x1,z0),(x1,z1),(x0,z1)]
def square(cx,cz,size,theta_deg):
    a=math.radians(theta_deg);c,s=math.cos(a),math.sin(a)
    return [(cx+c*x-s*z,cz+s*x+c*z) for x,z in rectangle(-size/2,-size/2,size/2,size/2)]
def interiors_overlap(a,b,tolerance=1e-12):
    for poly in (a,b):
        for p,q in zip(poly,poly[1:]+poly[:1]):
            axis=(-(q[1]-p[1]),q[0]-p[0]);norm=math.hypot(*axis);axis=(axis[0]/norm,axis[1]/norm)
            aa=[x*axis[0]+z*axis[1] for x,z in a];bb=[x*axis[0]+z*axis[1] for x,z in b]
            if min(max(aa),max(bb))-max(min(aa),min(bb))<=tolerance:return False
    return True
def point_segment_distance(p,a,b):
    dx,dz=b[0]-a[0],b[1]-a[1];t=((p[0]-a[0])*dx+(p[1]-a[1])*dz)/(dx*dx+dz*dz);t=min(1,max(0,t))
    return math.hypot(p[0]-a[0]-t*dx,p[1]-a[1]-t*dz)
def polygon_distance(a,b):
    if interiors_overlap(a,b):return 0.
    return min(point_segment_distance(p,v,w) for points,edges in ((a,b),(b,a)) for p in points for v,w in zip(edges,edges[1:]+edges[:1]))
def canonical_degrees(angles):
    a=[float(v) for v in angles]
    if len(a)!=4 or not all(math.isfinite(v) for v in a):raise ValueError('Four finite angles required')
    return [(v+180)%360-180 for v in a]
def require_initial_solve_release(config):
    if config['execution']['initial_solve_released'] is not True:raise RuntimeError('Initial evaluation not released')
def layout(config,angles_deg=None,heights_mm=None,xs_mm=None):
    g=config['geometry_mm'];theta=canonical_degrees(config['angles']['initial_deg_left_to_right'] if angles_deg is None else angles_deg)
    if config['angles']['mode']!='body_and_magnetization':raise ValueError('Coupled body and source rotation required')
    heights=list(g['initial_centers_z_mm'] if heights_mm is None else heights_mm);xs=list(g['initial_centers_x_mm'] if xs_mm is None else xs_mm)
    if len(heights)!=4 or not all(math.isfinite(z) and 3-1e-10<=z<=7+1e-10 for z in heights):raise ValueError('Heights outside original [3,7] mm bounds')
    if len(xs)!=4 or not all(math.isfinite(x) and lo-1e-10<=x<=hi+1e-10 for x,(lo,hi) in zip(xs,g['horizontal_bounds_mm'])):raise ValueError('x outside original centers +/-2 mm')
    if g['inner_centers_x_mm']!=[-46/3,-43/6,43/6,46/3]:raise ValueError('Original x bounds reference changed')
    if g['inner_sizes_mm']!=[5.,3.,3.,5.] or config['strengths']['inner_fixed']!=[1.]*4:raise ValueError('Sizes/source strengths changed')
    if g['yoke']!=[-30.,-5.,30.,0.] or g['main_left']!=[-30.,0.,-20.,10.] or g['main_right']!=[20.,0.,30.,10.]:raise ValueError('Fixed geometry changed')
    if config['ROI']['center_mm']!=[0.,18.] or config['ROI']['width_mm']!=10 or config['ROI']['thickness_mm']!=2 or config['ROI']['remove_linear_trend'] is not False:raise ValueError('Fixed ROI/objective changed')
    names=['steel','mag_left','mag_right']+[f'mag_inner_{i}' for i in range(4)]
    polys=[rectangle(*g[k]) for k in ('yoke','main_left','main_right')]+[square(x,z,s,t) for x,z,s,t in zip(xs,heights,g['inner_sizes_mm'],theta)]
    gaps=[min(p[1] for p in a) for a in polys[3:]];clearances=[];nearest=[float('inf')]*4;eps=config['design']['clearance_mm']
    for i in range(3,7):
        for j in range(i):
            gap=polygon_distance(polys[i],polys[j]);clearances.append(dict(pair=[names[j],names[i]],distance_mm=gap))
            nearest[i-3]=min(nearest[i-3],gap)
            if j>=3:nearest[j-3]=min(nearest[j-3],gap)
            if gap<eps-1e-9:raise ValueError(f'Invalid geometry: {names[j]}/{names[i]} distance {gap:.12g} mm below {eps}')
    roi_gap=17-max(p[1] for poly in polys[3:] for p in poly)
    if roi_gap<eps:raise ValueError('Moving solid enters fixed ROI bounding rectangle')
    return dict(solids=[dict(domain=i+3,name=n,vertices_mm=p) for i,(n,p) in enumerate(zip(names,polys))],shape_angles_deg=theta,magnetization_angles_deg=theta,inner_centers_x_mm=xs,inner_centers_z_mm=heights,inner_sizes_mm=g['inner_sizes_mm'],actual_yoke_gaps_mm=gaps,pair_clearances_mm=clearances,minimum_clearance_mm=min(nearest),nearest_solid_gaps_mm=nearest,ROI_vertical_separation_mm=roi_gap,central_region_is_air=True)
def geometry_signature(config,angles_deg=None,heights_mm=None,xs_mm=None):
    payload=dict(solids=layout(config,angles_deg,heights_mm,xs_mm)['solids'],numerics=config['numerics'])
    return hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()