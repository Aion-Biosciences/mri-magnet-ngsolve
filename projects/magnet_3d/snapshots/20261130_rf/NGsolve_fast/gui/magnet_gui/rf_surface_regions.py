"""Planar upward-face copper deposition with preserved IBC patch boundaries.

All geometry is in metres. "Top" means every exposed PLANAR face whose
outward normal has positive global Z, including tilted faces. Curved faces
are excluded explicitly, not approximated by their bounding-box upper plane.
Deposition thickness is measured along each selected face normal.
"""
from __future__ import annotations

import math
import re
import numpy as np

MODEL = 'planar_upward_face_normal_deposition/1.0'


def _union(items):
    items=list(items)
    if not items:
        return None
    result=items[0]
    for item in items[1:]:
        result=result+item
    return result


def planar_surface_normal(face, tolerance=1e-9):
    """Return a geometric plane normal, rejecting nonplanar surfaces.

    CAD surface normals are checked at independent parameter locations and
    all trimming vertices must lie in the same plane. Outward orientation is
    determined separately against the solid, not from vertex winding/order.
    """
    try:
        samples=[np.asarray(list(face.surf.Normal(u,v)),dtype=float)
                 for u,v in ((0.,0.),(.173,.419),(.641,.271),(1.137,.833))]
        point=np.asarray(list(face.surf.Value(0.,0.)),dtype=float)
    except Exception as exc:
        raise ValueError('Cannot evaluate a planar face normal') from exc
    normal=samples[0]
    if not np.isfinite(normal).all() or np.linalg.norm(normal)<=0:
        raise ValueError('Invalid CAD surface normal')
    normal=normal/np.linalg.norm(normal)
    if any(not np.isfinite(n).all() or np.linalg.norm(n/np.linalg.norm(n)-normal)>1e-8 for n in samples):
        raise ValueError('Normal extrusion is supported for planar faces only')
    vertices=[np.asarray(list(vertex.p),dtype=float) for vertex in face.vertices]
    if not vertices or any(abs(np.dot(vertex-point,normal))>tolerance for vertex in vertices):
        raise ValueError('Trimming vertices do not describe a planar face')
    return normal


def outward_planar_normal(face, solid):
    """Orient a plane by testing thin prisms against the actual solid."""
    from netgen.occ import Vec
    normal=planar_surface_normal(face)
    bounds=np.asarray([list(point) for point in solid.bounding_box],dtype=float)
    scale=float(np.max(bounds[1]-bounds[0]))
    step=max(1e-6,scale*1e-4)
    area=float(face.mass)
    if not np.isfinite(area) or area<=0:
        raise ValueError('Zero-area top face')
    positive=face.Extrude(Vec(*(normal*step)))
    negative=face.Extrude(Vec(*(-normal*step)))
    denominator=area*step
    inside_positive=max(0.,float((positive*solid).mass))/denominator
    inside_negative=max(0.,float((negative*solid).mass))/denominator
    if inside_positive<.01 and inside_negative>.99:
        return normal
    if inside_negative<.01 and inside_positive>.99:
        return -normal
    raise ValueError('Cannot determine exposed face orientation without a resolved thin gap')


def classify_planar_upward_faces(solid, *, normal_z_tolerance=1e-8):
    """Return actual outward planar faces and an explicit curved exclusion list."""
    selected=[];curved=[]
    for index,face in enumerate(solid.faces):
        try:
            planar_surface_normal(face)
        except ValueError:
            curved.append(dict(face_index=index,area_m2=float(face.mass),
                               reason='Nonplanar face excluded by planar-top definition'))
            continue
        normal=outward_planar_normal(face,solid)
        if normal[2]>normal_z_tolerance:
            selected.append(dict(face=face,face_index=index,outward_normal=normal,
                                 area_m2=float(face.mass),center_m=list(face.center)))
    if not selected:
        raise ValueError('No upward-facing planar surface; curved top coating requires a separate offset-surface model')
    return selected,curved


def build_top_coated_body(solid, thickness_m, body_tag, *, occlusion=None):
    """Return (partitioned solid, patch records, geometry metadata).

    ``occlusion`` is the union (or a list) of OTHER assembled bodies. Contact
    footprints are removed from each deposition face, and occupied volume is
    removed from the deposited film. Free surfaces beneath a separated body
    are still exterior surfaces: this is not a line-of-sight shadow model.

    Return uses OCC Glue([substrate, film]), retaining thin lateral film faces
    and material/interface partitions. Do not Fuse/UnifySameDomain it before
    cutting air: that would merge coplanar base/film sides and lose patch tags.
    All exposed film faces, including lateral edges, carry the copper stack.
    Local planar IBC is still an approximation at the deposited film edge.
    """
    from netgen.occ import Glue,Vec
    if isinstance(thickness_m,bool) or not math.isfinite(float(thickness_m)) or float(thickness_m)<=0:
        raise ValueError('Top copper thickness must be positive and finite')
    thickness=float(thickness_m)
    if thickness<5e-7:
        raise ValueError('Explicit top coating below 0.5 micrometre is under the supported CAD tolerance')
    if not isinstance(body_tag,str) or re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*',body_tag) is None:
        raise ValueError('Invalid surface-region boundary tag')
    if isinstance(occlusion,(tuple,list)):
        occlusion=_union(occlusion)
    selected,curved=classify_planar_upward_faces(solid)
    base_tag=body_tag+'_base';cu_tag=body_tag+'_top'
    solid.faces.name=base_tag
    films=[];footprints=[];uncovered_area=0.
    for item in selected:
        face=item['face'];normal=item['outward_normal']
        exposed=face if occlusion is None else face-occlusion
        area=sum(float(piece.mass) for piece in exposed.faces)
        uncovered_area+=max(0.,item['area_m2']-area)
        for piece in exposed.faces:
            if float(piece.mass)<=1e-20:
                continue
            # CAD Boolean face clipping preserves the actual sloped support.
            film=piece.Extrude(Vec(*(normal*thickness)))-solid
            if occlusion is not None:
                film=film-occlusion
            if not film.solids or float(film.mass)<=1e-24:
                continue
            films.append(film)
            footprints.append(dict(source_face_index=item['face_index'],
                                   outward_normal=normal.tolist(),area_m2=float(piece.mass),
                                   center_m=list(piece.center),normal_thickness_m=thickness))
    film_union=_union(films)
    if film_union is not None:
        film_union.faces.name=cu_tag
    # Preserve volume partitions: air subtraction removes internal substrate /
    # film interfaces while retaining distinct exterior edge-band face names.
    finished=Glue([solid,film_union]) if film_union is not None else solid
    before=np.asarray([list(point) for point in solid.bounding_box],dtype=float)
    after=np.asarray([list(point) for point in finished.bounding_box],dtype=float)
    patches=[dict(boundary=base_tag,additional_cu_m=0.,coverage='base',model='Existing plating stack')]
    if film_union is not None:
        patches.append(dict(boundary=cu_tag,additional_cu_m=thickness,coverage='top',
                            model='Added copper on exposed upward planar face and its film edges'))
    footprint_area=sum(row['area_m2'] for row in footprints)
    edge_area=max(0.,sum(float(face.mass) for face in film_union.faces)-2*footprint_area) if film_union is not None else 0.
    metadata=dict(model=MODEL,definition='exposed planar face with outward normal dot global +Z > 1e-8',
                  thickness_direction='outward face normal',thickness_m=thickness,
                  selected_faces=footprints,excluded_curved_faces=curved,
                  masked_contact_area_m2=uncovered_area,coating_volume_m3=float(film_union.mass) if film_union is not None else 0.,
                  coating_applied=film_union is not None,film_edge_area_estimate_m2=edge_area,
                  film_edge_fraction_estimate=edge_area/max(edge_area+footprint_area,1e-300),
                  base_bounds_m=before.tolist(),finished_bounds_m=after.tolist(),
                  bounding_boxes_include_cad_tolerance=True,
                  finished_top_z_m=float(after[1,2]),
                  preview_global_z_expansion_is_only_envelope=True,
                  preserve_glued_partitions_for_boundary_tags=True,
                  limitations=['Curved surfaces are excluded by the planar-top definition.',
                               'Normal-extruded planar films do not resolve rounding at their edges.',
                               'Film-edge surface impedance uses the same local stack approximation as its face.'])
    return finished,patches,metadata
