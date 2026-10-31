"""28 angles: center/near/outer for nine left-right pairs, plus main angle."""
import math
import numpy as np
from outer_geometry import derive, LO, HI
from case_spec import solids as polygons, signed_gap

def slab_geometry(template):
    depth=float(template['physical_depth_mm'])
    assert depth in (60.,80.,100.)
    length=(depth-4.)/5
    names=('front_outer','front_near','center','back_near','back_outer')
    intervals={name:(round(-depth/2+i*(length+1),10),round(-depth/2+i*(length+1)+length,10)) for i,name in enumerate(names)}
    return depth,length,intervals
GROUP = {'center': 0, 'front_near': 1, 'back_near': 1, 'front_outer': 2, 'back_outer': 2}
KINDS = ('center','near','outer')


def parent_angles(template, x, segment):
    a = np.zeros(18)
    for j, pair in enumerate(template['symmetry']['pairs']):
        t = x[3*j+KINDS.index(segment)]
        a[pair['left_index_0based']] = -t
        a[pair['right_index_0based']] = t
    return a


def prism_gap(a, b):
    dy = max(0., a['y_interval_mm'][0]-b['y_interval_mm'][1],
             b['y_interval_mm'][0]-a['y_interval_mm'][1])
    planar = signed_gap(a['vertices_mm'], b['vertices_mm'])
    return math.hypot(dy, max(0., planar)) if dy > 0 else planar


def geometry(template, x):
    depth,length,intervals=slab_geometry(template)
    x = np.asarray(x, dtype=float)
    assert x.shape == (28,) and np.isfinite(x).all()
    alpha = math.degrees(x[-1]); cs = {}
    for kind in KINDS:
        a = np.rad2deg(parent_angles(template, x, kind))
        c = derive(template, alpha, a.tolist(), check=False)
        cs[kind] = (c, polygons(c, a.tolist()))
    c, ps = cs['center']
    result = [dict(name=name, vertices_mm=ps[i], y_interval_mm=[-depth/2, depth/2])
              for i, name in enumerate(('steel', 'mag_left', 'mag_right'))]
    mapping = {}
    for j, pair in enumerate(template['symmetry']['pairs']):
        for side, sign in (('left', -1.), ('right', 1.)):
            index = pair[side+'_index_0based']
            for segment in intervals:
                variable = 3*j+GROUP[segment]
                poly = cs[KINDS[GROUP[segment]]][1][3+index]
                name = f'mag_inner_{index}_{segment}'
                result.append(dict(name=name, vertices_mm=poly, y_interval_mm=list(intervals[segment]),
                                   parent_index=index, segment=segment))
                mapping[name] = dict(variable=variable, sign=sign, parent_index=index,
                                     center_xz_mm=template['geometry_mm']['inner_centers_xz_mm'][index])
    return c, result, mapping


def constraints(template, x):
    # Distinct y slabs have a fixed >=1 mm gap, hence satisfy >=0.5 mm for every angle.
    # Front/back are identical; use one slab for each of three angle groups.
    _, s, _ = geometry(template, x)
    gaps = []
    for layer in ('center', 'back_near', 'back_outer'):
        group = s[:3]+[q for q in s[3:] if q['segment'] == layer]
        for i in range(3, len(group)):
            gaps.extend(signed_gap(group[i]['vertices_mm'], q['vertices_mm'])-.5 for q in group[:i])
    return np.asarray(gaps)


def constraint_jac(template, x):
    x = np.asarray(x); h = 1e-6; e = np.eye(len(x))
    return np.column_stack([(constraints(template, x+h*d)-constraints(template, x-h*d))/(2*h) for d in e])


def valid(template, x):
    return (len(x) == 28 and np.isfinite(x).all() and LO-1e-12 <= x[-1] <= HI+1e-12
            and np.min(constraints(template, x)) >= -1e-8)


def build(template, x, mean_floor=.028):
    depth,length,intervals=slab_geometry(template)
    x = np.asarray(x, dtype=float)
    c, s, mapping = geometry(template, x)
    assert valid(template, x), 'Infeasible segmented geometry'
    gaps = [dict(a=s[i]['name'], b=q['name'], distance_mm=prism_gap(s[i], q))
            for i in range(3, len(s)) for q in s[:i]]
    gap = min(q['distance_mm'] for q in gaps)
    assert gap >= .5-1e-8
    br = 4*math.pi*1e-7*c['magnet']['mur']*c['magnet']['Hc_A_m']
    magnets = {}
    for name, key in [('mag_left','main_left_direction_xz'), ('mag_right','main_right_direction_xz')]:
        a, b = c['magnet'][key]; magnets[name] = dict(Br_xyz_T=[br*a, 0., br*b], strength=1.)
    for name, v in mapping.items():
        angle = v['sign']*x[v['variable']]
        magnets[name] = dict(Br_xyz_T=[br*math.cos(angle), 0., br*math.sin(angle)], strength=1.)
    for i, q in enumerate(s): q['domain'] = i+3
    guard = dict(c['geometry_guard'], axial_split_gap_mm=1., axial_total_length_mm=depth,
                 segment_length_mm=length)
    return dict(formulation='3D_H1_scalar_potential_full_domain', depth_mm=depth,
                layout=dict(solids=s, gaps=gaps, minimum_inner_clearance_mm=gap, geometry_fixed=False),
                magnets=magnets, mur=c['magnet']['mur'], steel=c['steel'], ROI=template['ROI'],
                objective=template['optimization_objective'], air_partition_policy='original',
                mean_floor_T=mean_floor, outer_angle_deg=math.degrees(x[-1]), angles_rad=x.tolist(),
                geometry_guard=guard, segment_variables=mapping,
                ROI_definition='uniform volume ellipsoid 15x10x3 mm at configured center')


def stencil(template, x, j, h):
    choices = []
    for sign in (1., -1.):
        step = sign*h
        for _ in range(13):
            y = np.asarray(x).copy(); y[j] += step
            if valid(template, y): choices.append((abs(step), step, y)); break
            step *= .5
    if not choices: raise ValueError('No feasible stencil')
    _, step, y = max(choices, key=lambda item:item[0])
    return y, step
