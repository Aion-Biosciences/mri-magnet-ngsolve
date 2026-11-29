"""Human-readable identity derived from current conditions, never source labels.

This is descriptive only: it does not rename an input object, normalize physics,
generate CAD or start a field solve. Exact conditions remain in the saved project.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re

from .geometry import geometry_bounds


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _display(value):
    return format(float(value), '.8g') if _number(value) else '?'


def _slug_number(value):
    return _display(value).replace('-', 'm').replace('.', 'p').replace('+', '')


def _section(body):
    """Measure a section in its own frame instead of its rotated bounding box."""
    geometry = body['geometry']
    kind = geometry.get('kind', 'prism')
    if kind == 'cylinder':
        return dict(kind='circle', diameter_mm=2*geometry['radius_mm'])
    if kind == 'prism':
        points = geometry.get('vertices_mm', [])
        if len(points) == 4:
            edges = [[points[(i+1) % 4][k]-points[i][k] for k in (0, 1)] for i in range(4)]
            lengths = [math.hypot(*v) for v in edges]
            if min(lengths) > 0 and all(
                    abs(sum(edges[i][k]*edges[(i+1) % 4][k] for k in (0, 1)))
                    <= 1e-8*lengths[i]*lengths[(i+1) % 4] for i in range(4)) and all(
                    math.dist(edges[i], [-v for v in edges[i+2]]) <= 1e-7*max(lengths)
                    for i in (0, 1)):
                return dict(kind='rectangle', side_lengths_mm=sorted(lengths[:2]))
        area = abs(sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(points, points[1:]+points[:1])))/2
        return dict(kind='polygon', vertex_count=len(points), area_mm2=area)
    return dict(kind=kind)


def _section_key(section):
    if section['kind'] == 'rectangle':
        return ('rectangle', *(round(v, 7) for v in section['side_lengths_mm']))
    if section['kind'] == 'circle':
        return ('circle', round(section['diameter_mm'], 7))
    return (section['kind'], section.get('vertex_count'), round(section.get('area_mm2', 0.), 7))


def _section_text(key, ascii_only=False):
    if key[0] == 'rectangle':
        parts = [_display(v) for v in key[1:]]
        return ('x'.join(parts) if ascii_only else ' × '.join(parts)+' mm角柱')
    if key[0] == 'circle':
        return ('dia' if ascii_only else 'φ')+_display(key[1])+('' if ascii_only else ' mm円柱')
    return 'custom' if ascii_only else '任意断面'


def _angle_records(project, magnets):
    # Match solver_adapter.active_variables(): the old inner
    # optimization_enabled=False was a stage-2 capability flag, not a fixed flag.
    outer = {'outer_angle_'+g['id']: g['angle'] for g in project.get('outer_layout', {}).get('groups', [])}
    records = []
    for variable in project.get('design_variables', []):
        ids = variable.get('body_ids', [])
        actual_ids = [bid for bid in ids if bid in magnets]
        if not actual_ids:
            continue
        if variable['id'] in outer:
            enabled = outer[variable['id']]['mode'] == 'optimize'
        else:
            fixed = [bool(magnets[bid].get('fixed')) or magnets[bid].get('magnetization', {}).get('mode') == 'fixed'
                     for bid in actual_ids]
            enabled = (not variable.get('fixed', False) and not all(fixed)
                       and variable.get('min_deg', 0) < variable.get('max_deg', 0))
        records.append(dict(id=variable['id'], kind=variable.get('kind', 'angle'),
                            body_ids=actual_ids, optimization_enabled=enabled,
                            value_deg=variable.get('value_deg'), min_deg=variable.get('min_deg'), max_deg=variable.get('max_deg')))
    return records


def describe_condition(project):
    """Return ``title``, short ASCII ``filename_slug`` and a structured summary.

    Bodies and physical contacts determine counts, dimensions and outer status.
    Source labels and cached recipe dimensions are deliberately not used. Number
    grouping tolerates floating point rotation noise; per-body values are kept.
    The short hash distinguishes conditions sharing the abbreviated filename.
    """
    magnets = {body['id']: body for body in project['bodies'] if body['role'] == 'magnet'}
    yokes = [body for body in project['bodies'] if body['role'] == 'yoke']
    yoke_ids = {body['id'] for body in yokes}
    outer_ids = set()
    for contact in project.get('contacts', []):
        if contact.get('kind', contact.get('type')) != 'contact' or contact.get('full_support', True) is False:
            continue
        a, b = contact.get('a'), contact.get('b')
        if a in yoke_ids and b in magnets:
            outer_ids.add(b)
        if b in yoke_ids and a in magnets:
            outer_ids.add(a)
    for variable in project.get('design_variables', []):
        if variable.get('kind') == 'supported_rotation':
            outer_ids.update(bid for bid in variable.get('body_ids', []) if bid in magnets)

    bodies, sections, depths = [], {}, []
    measured_outer_angles = []
    for bid, body in magnets.items():
        section = _section(body)
        bounds = geometry_bounds(body['geometry'])
        interval = [bounds[0][1], bounds[1][1]]
        length = interval[1]-interval[0]
        family = 'outer' if bid in outer_ids else 'inner'
        key = (family, *_section_key(section))
        sections.setdefault(key, []).append(bid)
        depths.append(length)
        magnetization = body.get('magnetization', {})
        br = magnetization.get('Br_T', [])
        info = dict(id=bid, family=family, section=section, y_interval_mm=interval, length_y_mm=length,
                    material_id=magnetization.get('material_id', body.get('material_id')),
                    Br_magnitude_T=math.hypot(*br) if len(br) == 3 else None,
                    Br_vector_T=copy.deepcopy(br), mu_r=magnetization.get('mu_r'))
        if family == 'outer':
            try:
                from .outer_magnets import bottom_edge_vertices
                a, b = bottom_edge_vertices(body)
                side = 1 if (a[0]+b[0])/2 > 0 else -1
                actual = -side*math.degrees(math.atan2(b[1]-a[1], b[0]-a[0]))
                info['support_angle_deg'] = actual
                measured_outer_angles.append(actual)
            except (ValueError, KeyError, TypeError):
                info['support_angle_deg'] = None
        bodies.append(info)

    angle_records = _angle_records(project, magnets)
    active = sum(record['optimization_enabled'] for record in angle_records)
    inner_count, outer_count = len(magnets)-len(outer_ids), len(outer_ids)
    y_span = max((b['y_interval_mm'][1] for b in bodies), default=0.)-min((b['y_interval_mm'][0] for b in bodies), default=0.)
    unique_lengths = sorted({round(value, 7) for value in depths})
    section_groups = [dict(family=key[0], section_label=_section_text(key[1:]),
                           section=copy.deepcopy(next(b['section'] for b in bodies if b['id'] == ids[0])),
                           body_ids=ids, count=len(ids)) for key, ids in sorted(sections.items())]
    roi = copy.deepcopy(project.get('roi', {}))
    center = roi.get('center_mm', [None]*3)
    full_size = roi.get('full_dimensions_mm', [None]*3)
    yoke_summary = dict(count=len(yokes), thickness_mm=None, thickness_definition=None, support_profile=None)
    if yokes:
        bounds = [geometry_bounds(body['geometry']) for body in yokes]
        yoke_summary['bounds_mm'] = [[min(b[0][i] for b in bounds) for i in range(3)],
                                      [max(b[1][i] for b in bounds) for i in range(3)]]
        from .yoke_fit import describe_yoke_support
        support = describe_yoke_support(project)
        if support.get('available'):
            yoke_summary.update(thickness_mm=support['current_thickness_mm'],
                                thickness_definition='中央上面から共通基板下面までのZ方向距離',
                                support_profile=support['profile'])
        else:
            yoke_summary['thickness_unknown_reason'] = support.get('reason')
    summary = dict(units=dict(length='mm', angle='deg', field='T'),
                   magnet_count=len(magnets), inner_magnet_count=inner_count, outer_magnet_count=outer_count,
                   active_angle_count=active, fixed_angle_count=len(angle_records)-active,
                   section_groups=section_groups, magnet_depth_span_mm=y_span, segment_lengths_mm=unique_lengths,
                   bodies=bodies, angle_variables=angle_records, outer_support_angles_deg=measured_outer_angles,
                   roi=roi, yoke=yoke_summary, objective=copy.deepcopy(project.get('objective', {})),
                   constraints=copy.deepcopy(project.get('constraints', {})), numerics=copy.deepcopy(project.get('numerics', {})))

    title = [f'磁石{len(magnets)}個（内{inner_count}・外{outer_count}）', f'可変角{active}個']
    inner_sections = [key[1:] for key in sections if key[0] == 'inner']
    if len(inner_sections) == 1:
        title.append('内 '+_section_text(inner_sections[0]))
    elif inner_sections:
        title.append(f'内断面{len(inner_sections)}種')
    outer_sections = [key[1:] for key in sections if key[0] == 'outer']
    if len(outer_sections) == 1:
        title.append('外 '+_section_text(outer_sections[0]))
    elif outer_sections:
        title.append(f'外断面{len(outer_sections)}種')
    title.append(f'全奥行{_display(y_span)} mm')
    title.append(('1片'+_display(unique_lengths[0])+' mm') if len(unique_lengths) == 1 else f'片長{len(unique_lengths)}種')
    roi_label = {'ellipsoid': '楕円体', 'ellipse': '楕円'}.get(roi.get('shape'), str(roi.get('shape', '未設定')))
    center_label = 'z='+_display(center[2]) if center[:2] == [0, 0] else '('+','.join(_display(v) for v in center)+')'
    title.append('ROI '+roi_label+' '+ '×'.join(_display(v) for v in full_size)+' mm @'+center_label+' mm')
    if not yokes:
        title.append('ヨークなし')
    elif yoke_summary['thickness_mm'] is not None:
        title.append('ヨーク厚'+_display(yoke_summary['thickness_mm'])+' mm')
    else:
        title.append('ヨーク厚未判定')
    outer_angles = sorted({round(a, 7) for a in measured_outer_angles})
    if outer_angles:
        title.append('外角'+('/'.join(_display(a) for a in outer_angles) if len(outer_angles) <= 3 else f'{len(outer_angles)}種')+'°')

    # Include exact current geometry and physics in the discriminator while
    # ignoring the stale project title and external source/run identifiers.
    physical = {key: project.get(key) for key in ('units', 'bodies', 'design_variables', 'contacts', 'roi',
                                                 'objective', 'constraints', 'numerics', 'materials', 'outer_layout')}
    digest = hashlib.sha256(json.dumps(physical, sort_keys=True, ensure_ascii=False, allow_nan=False,
                                     separators=(',', ':')).encode('utf-8')).hexdigest()
    section_slug = _section_text(inner_sections[0], True).replace('.', 'p') if len(inner_sections) == 1 else f'mix{len(inner_sections)}'
    parts = [f'M{len(magnets)}I{inner_count}O{outer_count}', f'A{active}', section_slug,
             'D'+_slug_number(y_span), 'Z'+_slug_number(center[2]),
             'ROI'+'x'.join(_slug_number(v) for v in full_size)]
    if yoke_summary['thickness_mm'] is not None:
        parts.append('Yt'+_slug_number(yoke_summary['thickness_mm']))
    slug = re.sub(r'[^A-Za-z0-9_.-]', '_', '_'.join(parts))[:90].rstrip('_.-')+'_'+digest[:8]
    full_title = ' / '.join(title)
    return dict(version='condition-identity/1', title=full_title if len(full_title) <= 200 else full_title[:199]+'…', filename_slug=slug,
                physical_sha256=digest, summary=summary)
