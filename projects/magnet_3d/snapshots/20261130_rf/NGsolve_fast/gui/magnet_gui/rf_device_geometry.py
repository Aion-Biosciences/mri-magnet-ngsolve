"""Finite, connected RF-device geometry in metres.

The preview centre lines are converted to finite conductor solids. A visible
vertical source bridge closes the two physical terminals; its middle section
is the distributed voltage-source region. No circular reference coil replaces
the requested routing. Existing plated bodies are finished dimensions.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import numpy as np


def geometry_signature(project,design):
    values=dict(bodies=project.get('bodies',[]),roi=project.get('roi'),
                coil=design['coil'],pcb=design['pcb'],litz=design['litz'],coatings=design['coatings'])
    return hashlib.sha256(json.dumps(values,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def _minimum_thickness(geometry,bounds):
    if geometry.get('kind','prism')=='prism':
        polygon=np.asarray(geometry['vertices_mm'],float)*.001
        edges=np.roll(polygon,-1,axis=0)-polygon
        normals=np.column_stack((-edges[:,1],edges[:,0]))
        normals/=np.linalg.norm(normals,axis=1)[:,None]
        widths=np.ptp(polygon@normals.T,axis=0)
        return float(min(np.min(widths),bounds[1,1]-bounds[0,1]))
    if geometry.get('kind')=='cylinder':
        return min(geometry['radius_mm']*.001,bounds[1,1]-bounds[0,1])
    return float(np.min(bounds[1]-bounds[0]))


def _union(items):
    items = list(items)
    if not items:
        return None
    result = items[0]
    for item in items[1:]:
        result = result + item
    return result


def _validate_water_volume(sample, conductor, magnetic_bodies, substrates):
    """A water-filled ROI must not assign a second material to a solid."""
    if (sample*conductor).mass > 1e-18 or (magnetic_bodies is not None and (sample*magnetic_bodies).mass > 1e-18):
        raise ValueError('Water-filled ROI intersects a conductor or magnetic body')
    for substrate in substrates:
        if (sample*substrate).mass > 1e-18:
            raise ValueError('Water-filled ROI intersects an FR4 substrate; water and board volumes must be disjoint')


def _water_roi_solid(roi, occ):
    """Preserve an exact sphere instead of introducing degenerate spline poles."""
    from .geometry import _roi_shape
    dimensions=roi['full_dimensions_mm']
    if roi.get('shape')=='ellipsoid' and dimensions[0]==dimensions[1]==dimensions[2]:
        # A general affine transform converts even a uniform sphere to a
        # spline surface. Its coincident pole edges can fail after SI scaling.
        # OCC's native sphere is the identical physical volume with analytic
        # topology; unequal ellipsoid axes keep the general affine geometry.
        return occ.Sphere(occ.Pnt(*roi['center_mm']),dimensions[0]/2)
    return _roi_shape(roi,occ)[0]


def _validate_domain_enclosure(named_shapes,lower,upper):
    """Never silently truncate a completed conductor/coating at the air box."""
    lower,upper=np.asarray(lower,dtype=float),np.asarray(upper,dtype=float)
    for name,solid in named_shapes:
        bounds=np.asarray([list(point) for point in solid.bounding_box],dtype=float)
        if np.any(bounds[0]<lower-1e-12) or np.any(bounds[1]>upper+1e-12):
            raise ValueError('RF exterior domain does not enclose finished geometry '+str(name)+
                             '; increase domain padding (including added copper thickness)')


def _planar_trace(path, width, height, occ):
    """Smooth constant-width centre-line offset, extruded through copper."""
    points = np.asarray(path, dtype=float)
    if np.max(abs(points[:, 2]-points[0, 2])) > 1e-10:
        raise ValueError('Rectangular RF traces must lie in an XY plane')
    tangent = np.gradient(points[:, :2], axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    normal = np.column_stack((-tangent[:, 1], tangent[:, 0]))
    left, right = points[:, :2]+width/2*normal, points[:, :2]-width/2*normal
    z = float(points[0, 2]-height/2)
    make = lambda p: occ.Pnt(float(p[0]), float(p[1]), z)
    if len(points) == 2:
        outline = [make(left[0]), make(left[-1]), make(right[-1]), make(right[0])]
        edges = [occ.Segment(p, outline[(i+1) % 4]) for i, p in enumerate(outline)]
    else:
        edges = [occ.SplineInterpolation([make(p) for p in left]),
                 occ.Segment(make(left[-1]), make(right[-1])),
                 occ.SplineInterpolation([make(p) for p in right[::-1]]),
                 occ.Segment(make(right[0]), make(left[0]))]
    return occ.Face(occ.Wire(edges)).Extrude(occ.Vec(0, 0, height))


def _conductor_solid(item, occ):
    path = np.asarray(item['path_m'], dtype=float)
    section = item['section']
    if section['kind'] == 'rectangle':
        return _planar_trace(path, section['width_m'], section['height_m'], occ)
    radius = section['diameter_m']/2
    tangent = path[1]-path[0]
    tangent /= np.linalg.norm(tangent)
    if len(path) == 2:
        return occ.Cylinder(occ.Pnt(*path[0]), occ.Vec(*tangent), radius,
                            float(np.linalg.norm(path[-1]-path[0])))
    edge = occ.SplineInterpolation([occ.Pnt(*p) for p in path])
    face = occ.Face(occ.Wire([occ.Circle(edge.start, edge.start_tangent, radius)]))
    return occ.Pipe(occ.Wire([edge]), face)


def _source_bridge(preview, design, occ):
    positions = {p['id']: np.asarray(p['position_m'], dtype=float) for p in preview['terminals']}
    low, high = positions['port_1'], positions['port_2']
    if np.linalg.norm((high-low)[:2]) > 1e-9 or high[2] <= low[2]:
        raise ValueError('The source bridge requires vertically aligned ordered terminals')
    if design['coil']['kind'] == 'pcb':
        width = design['pcb']['trace_width_m']
        thicknesses = preview['summary']['copper_thicknesses_m']
        depth = min(thicknesses)
        x = float(low[0]-depth/2)
        xmin, xmax, ymin, ymax = x-depth/2, x+depth/2, low[1]-width/2, low[1]+width/2
        bottom, top = low[2]+thicknesses[0]/2, high[2]-thicknesses[-1]/2
        full = occ.Box(occ.Pnt(xmin, ymin, low[2]-thicknesses[0]/2),
                       occ.Pnt(xmax, ymax, high[2]+thicknesses[-1]/2))
        source = occ.Box(occ.Pnt(xmin, ymin, bottom), occ.Pnt(xmax, ymax, top))
        section = dict(kind='rectangle', width_m=width, height_m=depth)
    else:
        diameter = design['litz']['bundle_diameter_m']
        x = float(low[0]-diameter/2)
        bottom, top = low[2]+diameter/2, high[2]-diameter/2
        full = occ.Cylinder(occ.Pnt(x, low[1], low[2]), occ.Vec(0, 0, 1), diameter/2, high[2]-low[2])
        source = occ.Cylinder(occ.Pnt(x, low[1], bottom), occ.Vec(0, 0, 1), diameter/2, top-bottom)
        section = dict(kind='circle', diameter_m=diameter)
    if top-bottom <= 1e-7:
        raise ValueError('RF source bridge has no positive insulating gap length')
    record = dict(id='voltage_source_bridge', kind='source_bridge',
                  path_m=[[x, float(low[1]), float(high[2])], [x, float(low[1]), float(low[2])]],
                  section=section, length_m=float(high[2]-low[2]),
                  source_gap_m=float(top-bottom), source_direction=[0., 0., -1.],
                  source_voltage_convention='RMS impressed electromotive force in the finite central bridge',
                  included_in_impedance=True)
    return full, source, record


def build_device_mesh(project, design, *, maxh_m=None, conductor_maxh_m=None,
                      body_maxh_m=None, domain_padding_m=None, observation_maxh_m=None, order=1,
                      check_stop=None, progress=None, include_sample=True):
    """Mesh finite conductors, dielectrics and air outside finite metal bodies.

    Magnetic body interiors are removed for a coupled layered surface impedance
    treatment. Sharp edges are retained: the asymptotic surface model's edge
    limitation is recorded by the solver, never described as a resolved skin mesh.
    """
    import ngsolve as ng
    import netgen.occ as occ
    from netgen.meshing import MeshingParameters
    from .geometry import _occ_solid, geometry_bounds
    from .rf_geometry import build_geometry
    from .rf_schema import normalize_design

    design = normalize_design(design)
    preview = build_geometry(project, design)
    if preview['validation']['status'] != 'passed':
        raise ValueError('RF geometry rejected: '+'; '.join(preview['validation']['issues']))
    if order not in (1, 2, 3):
        raise ValueError('Device RF elements support order 1, 2 or 3')
    ng.SetNumThreads(1)
    if check_stop:
        check_stop()
    if progress:
        progress(dict(stage='geometry', message='Building requested coil routing, source bridge and finite bodies'))
    # OCC's absolute Boolean tolerances are unsuitable for 35-um foils and
    # small circular junctions when construction itself is performed in SI.
    # Build/fuse the winding in millimetres, then scale the final solids to SI.
    path_solids = []
    for conductor in preview['conductors']:
        item = copy.deepcopy(conductor)
        item['path_m'] = (np.asarray(item['path_m'])*1000).tolist()
        for key in ('width_m','height_m','diameter_m'):
            if key in item['section']:
                item['section'][key] *= 1000
        path_solids.append(_conductor_solid(item,occ))
    full_bridge, source, bridge_record = _source_bridge(preview, design, occ)
    full_bridge = full_bridge.Scale(occ.Pnt(0,0,0),1000)
    source = source.Scale(occ.Pnt(0,0,0),1000)
    whole_coil_mm = _union([*path_solids, full_bridge])
    coil = (whole_coil_mm-source).Scale(occ.Pnt(0,0,0),.001).mat('coil')
    source = (whole_coil_mm*source).Scale(occ.Pnt(0,0,0),.001).mat('sourcefeed')
    whole_coil = whole_coil_mm.Scale(occ.Pnt(0,0,0),.001)
    coil.faces.name = 'coil_surface'
    source.faces.name = 'feed_surface'
    if len(coil.solids) != 1:
        raise ValueError('Requested RF routing did not produce one connected winding solid: '+
                         str([(s.mass, tuple(s.center)) for s in coil.solids]))
    width = design['pcb']['trace_width_m'] if design['coil']['kind'] == 'pcb' else design['litz']['bundle_diameter_m']
    outer_bounds=[np.asarray(preview['bounds_m']),*[np.asarray(b['bounds_m']) for b in preview['finished_bodies']]]
    assembly_span=float(np.max(np.max([b[1] for b in outer_bounds],axis=0)-np.min([b[0] for b in outer_bounds],axis=0)))
    maxh_m = float(maxh_m or max(.001, preview['summary']['outer_diameter_m']/3,assembly_span/6))
    conductor_maxh_m = float(conductor_maxh_m or width/2)
    body_h_automatic=body_maxh_m is None
    body_maxh_m = float(body_maxh_m if body_maxh_m is not None else maxh_m/2)
    roi_dimensions=np.asarray(project['roi']['full_dimensions_mm'])*.001
    observation_maxh_m=float(observation_maxh_m if observation_maxh_m is not None else min(maxh_m/2,float(np.min(roi_dimensions))/6))
    if not np.isfinite([maxh_m,conductor_maxh_m,body_maxh_m,observation_maxh_m]).all() or min(maxh_m, conductor_maxh_m, body_maxh_m,observation_maxh_m) <= 0:
        raise ValueError('RF mesh sizes must be positive')
    coil.maxh = source.maxh = conductor_maxh_m
    # The thin foil thickness is geometrical, without replacing it by a sheet.
    # Edge-adaptive meshing and p refinement resolve its actual current profile.
    bodies, body_records = [], []
    finished = {b['body_id']: b for b in preview['finished_bodies']}
    uncoated={b['id']:_occ_solid(b['geometry'],occ).Scale(occ.Pnt(0,0,0),.001)
              for b in project.get('bodies',[]) if b.get('role') in ('magnet','yoke')}
    if len(uncoated)!=len(finished):raise ValueError('Magnetic-body identifiers must be unique')
    original=[b for b in project.get('bodies',[]) if b.get('role') in ('magnet','yoke')]
    original_bounds={b['id']:np.asarray(geometry_bounds(b['geometry']))*.001 for b in original}
    for i,left in enumerate(original):
        for right in original[i+1:]:
            lb,rb=original_bounds[left['id']],original_bounds[right['id']]
            if np.all(np.minimum(lb[1],rb[1])-np.maximum(lb[0],rb[0])>1e-9):
                a,b=uncoated[left['id']],uncoated[right['id']]
                if (a*b).mass>max(1e-18,min(a.mass,b.mass)*1e-6):
                    raise ValueError('Original magnetic-body volumes overlap: '+left['id']+' / '+right['id'])
    for index, body in enumerate(project.get('bodies', [])):
        if body.get('role') not in ('magnet', 'yoke'):
            continue
        solid = uncoated[body['id']]
        finish = finished[body['id']]
        extra = finish['additional_cu_m']
        name=f'metal_{index}'
        patches=[dict(boundary=name,additional_cu_m=extra,coverage=finish['coverage'])]
        coating_metadata=None
        if extra:
            if finish['coverage'] == 'all':
                # Sharp parallel offset avoids resolving a fictitious tiny
                # rounded-edge skin model; edge limitations remain explicit.
                solid = solid.Scale(occ.Pnt(0,0,0),1000).Offset(extra*1000,1e-6,joinType='intersection').Scale(occ.Pnt(0,0,0),.001)
            else:
                from .rf_surface_regions import build_top_coated_body
                solid,patches,coating_metadata=build_top_coated_body(solid,extra,name,
                    occlusion=[s for key,s in uncoated.items() if key!=body['id']])
        if coating_metadata is None:solid.faces.name=name
        bounds = np.asarray(geometry_bounds(body['geometry']))*.001
        minimum=_minimum_thickness(body['geometry'],bounds)
        effective_body_h=min(body_maxh_m,minimum/2) if body_h_automatic else body_maxh_m
        solid.faces.maxh=effective_body_h
        for patch in patches:
            body_records.append(dict(id=body['id'], role=body['role'],**patch,
                                     bounds_m=bounds.tolist(), center_m=((bounds[0]+bounds[1])/2).tolist(),
                                     minimum_extent_m=minimum,coating_geometry=coating_metadata,
                                     surface_maxh_m=effective_body_h))
        bodies.append(solid)
    body_union = _union(bodies)
    # Positive-volume intersections cannot be made consistent by an IBC.
    if body_union is not None and (whole_coil*body_union).mass > 1e-18:
        raise ValueError('Actual RF conductor intersects a finished magnetic body')
    substrates = []
    for i, item in enumerate(preview['substrates']):
        centre, size = np.array(item['center_m']), np.array(item['size_m'])
        shape = occ.Box(occ.Pnt(*(centre-size/2)), occ.Pnt(*(centre+size/2)))
        shape = shape-whole_coil
        if body_union is not None:
            shape = shape-body_union
        shape.mat(f'FR4_{i}');shape.faces.name = 'dielectric_interface';shape.maxh = maxh_m
        substrates.append(shape)
    sample = None
    if include_sample:
        sample = _water_roi_solid(project['roi'],occ).Scale(occ.Pnt(0, 0, 0), .001)
        _validate_water_volume(sample,whole_coil,body_union,substrates)
        sample.mat('sample');sample.faces.name = 'sample_interface';sample.maxh = observation_maxh_m
    bounds = [np.asarray(preview['bounds_m'])]
    bounds.extend(np.asarray(b['bounds_m']) for b in body_records)
    roi_center = np.asarray(project['roi']['center_mm'])*.001
    roi_radii = np.asarray(project['roi']['full_dimensions_mm'])*.0005
    bounds.append(np.array([roi_center-roi_radii, roi_center+roi_radii]))
    lower, upper = np.min([b[0] for b in bounds], axis=0), np.max([b[1] for b in bounds], axis=0)
    centre = (lower+upper)/2
    span = float(np.max(upper-lower))
    padding = float(domain_padding_m if domain_padding_m is not None else max(.005, span))
    if padding <= 0:
        raise ValueError('Positive finite magnetic domain padding is required')
    outer = occ.Box(occ.Pnt(*(lower-padding)), occ.Pnt(*(upper+padding)))
    outer.faces.name = 'outer'
    all_inside = [coil, source, *substrates, *([sample] if sample is not None else [])]
    _validate_domain_enclosure(
        [(f'volume_{i}',solid) for i,solid in enumerate(all_inside)]+
        [(body['id'],solid) for body,solid in zip(original,bodies)],lower-padding,upper+padding)
    air = outer
    for shape in [*all_inside, *bodies]:
        air = air-shape
    air.mat('air')
    shape = occ.Glue([air, *all_inside])
    if check_stop:
        check_stop()
    if progress:
        progress(dict(stage='mesh', maxh_m=maxh_m, conductor_maxh_m=conductor_maxh_m,
                      body_maxh_m=body_maxh_m, observation_maxh_m=observation_maxh_m,domain_padding_m=padding))
    parameters = MeshingParameters(maxh=maxh_m, grading=.4)
    # Resolve the observation region even when its water conductivity is zero
    # or the magnetic-only verification omits an explicit sample subdomain.
    for x in np.linspace(-1,1,5):
        for y in np.linspace(-1,1,5):
            for z in np.linspace(-1,1,5):
                if x*x+y*y+z*z<=1.0000001:
                    point=roi_center+roi_radii*np.array([x,y,z])
                    parameters.RestrictH(*point,observation_maxh_m)
    mesh = ng.Mesh(occ.OCCGeometry(shape).GenerateMesh(parameters))
    mesh.Curve(max(3, order+1))
    if check_stop:
        check_stop()
    preview = copy.deepcopy(preview)
    preview['conductors'].append(bridge_record)
    preview['summary']['total_conductor_length_m'] += bridge_record['length_m']
    preview['summary']['source_bridge_included'] = True
    if design['coil']['kind'] == 'litz':
        preview['summary']['junction_model'] = 'connected intersecting circular sweeps; actual product bend/termination CAD unresolved'
    records = dict(geometry=preview, bodies=body_records, source_bridge=bridge_record,
                   geometry_signature=geometry_signature(project,design),
                   maxh_m=maxh_m, conductor_maxh_m=conductor_maxh_m, body_maxh_m=body_maxh_m,
                   observation_maxh_m=observation_maxh_m,
                   domain_padding_m=padding, domain_bounds_m=[(lower-padding).tolist(), (upper+padding).tolist()],
                   scale_m=max(width, 1e-4), include_sample=include_sample,
                   coating_geometry='existing finished dimensions; additional Cu changes outer surface',
                   coating_contact_model='post-assembly exposed coating on the perfectly bonded metal exterior; buried plating is excluded from RF surfaces',
                   body_model='finite exterior with locally planar layered surface impedance')
    return mesh, records
