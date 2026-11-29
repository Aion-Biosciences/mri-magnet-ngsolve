"""Connected RF routing preview and conservative clearance checks, in SI.

This module never meshes or solves. Polygonal paths are preview centerlines;
their approximation tolerance is included in the conservative ROI test.
"""
from __future__ import annotations

import math

from .geometry import geometry_bounds
from .rf_schema import normalize_design

FORMAT = 'magnet-rf-geometry/1.0'


def _distance(a, b):
    return math.sqrt(sum((a[k]-b[k])**2 for k in range(3)))


def _segment_qmin(a, b, center, radii):
    """Exact minimum ellipsoid quadratic along a polygonal line segment."""
    u = [(a[k]-center[k])/radii[k] for k in range(3)]
    v = [(b[k]-a[k])/radii[k] for k in range(3)]
    vv = sum(x*x for x in v)
    t = max(0., min(1., -sum(x*y for x, y in zip(u, v))/vv)) if vv else 0.
    return sum((u[k]+t*v[k])**2 for k in range(3))


def _section_radius(section):
    if section['kind'] == 'circle':
        return section['diameter_m']/2
    return math.hypot(section['width_m'], section['height_m'])/2


def _path_bounds(path, section):
    # Rectangular tracks are horizontal except explicit vertical vias. Expansion
    # by the section's circumscribed radius is conservative for all segments.
    r = _section_radius(section)
    return [[min(p[k] for p in path)-r for k in range(3)],
            [max(p[k] for p in path)+r for k in range(3)]]


def build_geometry(project, design):
    d = normalize_design(design)
    c, pcb, litz = d['coil'], d['pcb'], d['litz']
    issues, warnings = [], []
    solids = [b for b in project.get('bodies', []) if b.get('role') in ('magnet', 'yoke')]
    if not any(b.get('role') == 'magnet' for b in solids):
        raise ValueError('RF基準面を定義する磁石がありません。保存済み配置を選んでください。')
    original_bounds = [(b, [[v*.001 for v in row] for row in geometry_bounds(b['geometry'])]) for b in solids]
    coats = d['coatings']
    added = coats['additional_cu']
    finished = []
    for body, bounds in original_bounds:
        selected = added['target'] == 'both' or (body['role'] == 'magnet' and added['target'] == 'magnets') or (body['role'] == 'yoke' and added['target'] == 'yoke')
        thick = added['thickness_m'] if selected else 0.
        lo, hi = [list(row) for row in bounds]
        if added['coverage'] == 'all':
            lo = [v-thick for v in lo]
            hi = [v+thick for v in hi]
        else:
            hi[2] += thick
        finished.append(dict(body_id=body.get('id'), role=body['role'], bounds_m=[lo, hi],
                             additional_cu_m=thick, coverage=added['coverage']))
    highest = max(b['bounds_m'][1][2] for b in finished)
    base = highest+c['clearance_m']+c['lift_m']
    required_gap = max(.001, d['optimization']['constraints']['min_clearance_m'])
    if c['clearance_m']+c['lift_m'] < required_gap-1e-12:
        issues.append('設定した最小隙間制約を満たしていません。')
    unknown_coating = any(x['thickness_m'] is None for key in ('magnet_layers', 'yoke_layers') for x in coats[key])
    if unknown_coating:
        warnings.append('既存めっき厚は未確認です。保存した部品外形を既存仕上がり外形として使用し、追加Cu厚だけを外側へ加えています。')
    if coats['contact'] == 'unknown':
        warnings.append('磁石・ヨークの導通状態は未確認です。RF損失の計算前に設定してください。')
    if any(m['status'] in ('unknown', 'assumed') for m in d['materials'].values()):
        warnings.append('RF材料に未確認・仮定値があります。このプレビューはQやRF性能を検証しません。')
    if c['kind'] == 'litz':
        warnings.append('リッツ線は束外形の表示です。素線の撚り、端末の丸み、RF損失は未検証です。')
        if litz['product_id'].startswith('unconfirmed_') or litz['twist_pitch_m'] is None:
            warnings.append('リッツ線の製品・撚り仕様が未確認です。表示用の束径を実製品の保証値として扱いません。')
    if d['numerics']['backend'] == 'gpu':
        warnings.append('GPUは希望設定です。複素RFのGPU実行能力は後続章で検証します。')
    if d['receiver']['observation'] == 'receiver_output' and (d['receiver']['observation_time_s'] is None or d['receiver']['window_s'] is None):
        warnings.append('回路出力SNRには観測時刻・観測窓・受信フィルタの定義が必要です。現段階では評価しません。')
    width = pcb['trace_width_m'] if c['kind'] == 'pcb' else litz['bundle_diameter_m']
    pitch = width+c['gap_m']
    r0 = c['inner_diameter_m']/2+width/2
    turns = c['turns']
    r1 = r0+turns*pitch
    outer_diameter = 2*r1+width
    if outer_diameter > 2:
        issues.append('生成したコイル外径が2 mを超えています。')
    max_diameter = d['optimization']['constraints']['max_outer_diameter_m']
    if max_diameter is not None and outer_diameter > max_diameter+1e-12:
        issues.append('コイル外径が指定した上限を超えています。')
    # Radial pitch alone overestimates normal separation of Archimedean turns.
    normal_pitch_lower = pitch*r0/math.sqrt(r0*r0+(pitch/(2*math.pi))**2)
    if normal_pitch_lower <= width+1e-10:
        issues.append('巻線同士の間隙が不足し、接触する可能性があります。巻線間隙を増やしてください。')
    if c['kind'] == 'litz' and r0 < litz['min_bend_radius_m']:
        issues.append('内周の曲げ半径がリッツ線の指定最小曲げ半径より小さくなっています。')
    if c['kind'] == 'pcb' and pcb['via_diameter_m'] > width:
        issues.append('ビア外径が配線幅より大きい設定です。パッド拡幅は現テンプレートでは未対応です。')
    cx, cy = c['center_xy_m']
    conductors, terminals, substrates = [], [], []
    nodes, edges = {}, []
    steps = max(96, turns*128)
    # A conservative bound for the Archimedean curve/chord approximation.
    dtheta = 2*math.pi*turns/steps
    chord_error = (r1+2*pitch/(2*math.pi))*dtheta*dtheta/8

    def point(radius, angle, z):
        return [cx+radius*math.cos(angle), cy+radius*math.sin(angle), z]

    def add(identifier, kind, path, section, node_a, node_b, layer=None):
        path = [[float(v) for v in p] for p in path]
        for node, p in ((node_a, path[0]), (node_b, path[-1])):
            if node in nodes and _distance(nodes[node], p) > 1e-10:
                raise ValueError('RF配線の接続点が一致しません: '+node)
            nodes[node] = p
        edges.append(dict(id=identifier, start=node_a, end=node_b))
        conductors.append(dict(id=identifier, kind=kind, path_m=path, section=section,
                               material_id='Cu', layer=layer, start_node=node_a, end_node=node_b,
                               length_m=sum(_distance(a, b) for a, b in zip(path, path[1:])),
                               curve_tolerance_m=chord_error if kind == 'spiral' else 0.))

    def spiral(z, outward=True):
        pts = []
        for i in range(steps+1):
            fraction = i/steps
            radius = r0+(r1-r0)*(fraction if outward else 1-fraction)
            angle = 2*math.pi*turns*fraction
            pts.append(point(radius, angle, z))
        # Exact endpoint coordinates prevent roundoff mismatches at vias.
        pts[0] = point(r0 if outward else r1, 0., z)
        pts[-1] = point(r1 if outward else r0, 0., z)
        return pts

    if c['kind'] == 'pcb':
        thickness = pcb['layer_copper_thickness_m'] or [pcb['copper_thickness_m']]*pcb['layers']
        return_height = thickness[0]
        lower_return_z = base+return_height/2
        board_lower = base+return_height+c['bridge_clearance_m']
        board_size_xy = outer_diameter+2*pcb['substrate_margin_m']
        substrates.append(dict(id='base_FR4', material_id='FR4',
                                center_m=[cx, cy, board_lower+pcb['substrate_thickness_m']/2],
                                size_m=[board_size_xy, board_size_xy, pcb['substrate_thickness_m']]))
        zs = [board_lower+pcb['substrate_thickness_m']+thickness[0]/2]
        for i in range(1, pcb['layers']):
            bottom = zs[-1]+thickness[i-1]/2
            substrates.append(dict(id=f'interlayer_FR4_{i}', material_id='FR4',
                                    center_m=[cx, cy, bottom+pcb['layer_spacing_m']/2],
                                    size_m=[board_size_xy, board_size_xy, pcb['layer_spacing_m']]))
            zs.append(bottom+pcb['layer_spacing_m']+thickness[i]/2)
        via_section = dict(kind='circle', diameter_m=pcb['via_diameter_m'])
        for i, z in enumerate(zs):
            outward = pcb['connection'] == 'parallel' or i % 2 == 0
            a, b = (f'inner_{i}', f'outer_{i}') if outward else (f'outer_{i}', f'inner_{i}')
            add(f'spiral_{i}', 'spiral', spiral(z, outward),
                dict(kind='rectangle', width_m=width, height_m=thickness[i]), a, b, i)
        add('return_lower', 'bridge', [point(r1+c['lead_length_m'], 0., lower_return_z),
                                       point(r0, 0., lower_return_z)],
            dict(kind='rectangle', width_m=width, height_m=return_height), 'port_1', 'return_inner')
        add('feed_via', 'via', [nodes['return_inner'], nodes['inner_0']], via_section, 'return_inner', 'inner_0')
        if pcb['connection'] == 'series':
            for i in range(len(zs)-1):
                side = 'outer' if i % 2 == 0 else 'inner'
                add(f'series_via_{i}', 'via', [nodes[f'{side}_{i}'], nodes[f'{side}_{i+1}']],
                    via_section, f'{side}_{i}', f'{side}_{i+1}')
            last = len(zs)-1
            if last % 2 == 0:
                end_node = f'outer_{last}'
                end_z = zs[-1]
            else:
                end_z = zs[-1]+thickness[-1]/2+c['bridge_clearance_m']+thickness[-1]/2
                add('upper_return_via', 'via', [nodes[f'inner_{last}'], point(r0, 0., end_z)],
                    via_section, f'inner_{last}', 'upper_return_inner')
                end_node = 'upper_return_inner'
        else:
            for i in range(len(zs)-1):
                for side in ('inner', 'outer'):
                    add(f'parallel_{side}_via_{i}', 'via', [nodes[f'{side}_{i}'], nodes[f'{side}_{i+1}']],
                        via_section, f'{side}_{i}', f'{side}_{i+1}')
            end_node, end_z = f'outer_{len(zs)-1}', zs[-1]
        add('output_lead', 'lead', [nodes[end_node], point(r1+c['lead_length_m'], 0., end_z)],
            dict(kind='rectangle', width_m=width, height_m=thickness[-1]), end_node, 'port_2')
        summary_stack = dict(layers=pcb['layers'], connection=pcb['connection'],
                             copper_thicknesses_m=thickness, nominal_oz=pcb['nominal_oz'])
        warnings.append('PCBの戻り配線は基板下の絶縁ブリッジです。巻線層数とは別に表示し、部品・絶縁仕様は詳細設計で確認します。')
    else:
        diameter = litz['bundle_diameter_m']
        lower_return_z = base+diameter/2
        z = base+diameter+c['bridge_clearance_m']+diameter/2
        section = dict(kind='circle', diameter_m=diameter)
        add('spiral_0', 'spiral', spiral(z), section, 'inner_0', 'outer_0', 0)
        add('return_lower', 'bridge', [point(r1+c['lead_length_m'], 0., lower_return_z),
                                       point(r0, 0., lower_return_z)], section, 'port_1', 'return_inner')
        add('inner_riser', 'lead', [nodes['return_inner'], nodes['inner_0']], section, 'return_inner', 'inner_0')
        add('output_lead', 'lead', [nodes['outer_0'], point(r1+c['lead_length_m'], 0., z)],
            section, 'outer_0', 'port_2')
        summary_stack = dict(strands=litz['strands'], product_id=litz['product_id'],
                             bare_diameter_m=litz['bare_diameter_m'], bundle_diameter_m=diameter)
    terminals = [dict(id='port_1', label='端子1', position_m=nodes['port_1']),
                 dict(id='port_2', label='端子2', position_m=nodes['port_2'])]
    adjacency = {n: set() for n in nodes}
    for e in edges:
        adjacency[e['start']].add(e['end']); adjacency[e['end']].add(e['start'])
    visited, todo = set(), ['port_1']
    while todo:
        at = todo.pop()
        if at not in visited:
            visited.add(at); todo.extend(adjacency[at]-visited)
    if visited != set(nodes) or 'port_2' not in visited:
        issues.append('端子間の導体接続が成立していません。')

    roi = project.get('roi', {})
    roi_hits = []
    if roi.get('shape') != 'ellipsoid':
        warnings.append('試料との干渉検査には3D楕円体ROIが必要です。現在のROI形式は未対応です。')
        issues.append('試料ROIとの干渉を検査できません。')
    else:
        center = [float(x)*.001 for x in roi.get('center_mm', [])]
        radii = [float(x)*.0005 for x in roi.get('full_dimensions_mm', [])]
        if len(center) != 3 or len(radii) != 3 or not all(math.isfinite(x) for x in center+radii) or min(radii) <= 0:
            raise ValueError('試料ROIの中心・寸法が不正です。')
        for conductor in conductors:
            radius = _section_radius(conductor['section'])+conductor['curve_tolerance_m']
            bound = (1+radius/min(radii))**2
            if any(_segment_qmin(a, b, center, radii) <= bound for a, b in zip(conductor['path_m'], conductor['path_m'][1:])):
                roi_hits.append(conductor['id'])
        for substrate in substrates:
            nearest = [max(substrate['center_m'][k]-substrate['size_m'][k]/2,
                           min(center[k], substrate['center_m'][k]+substrate['size_m'][k]/2)) for k in range(3)]
            if sum(((nearest[k]-center[k])/radii[k])**2 for k in range(3)) <= 1:
                roi_hits.append(substrate['id'])
        if roi_hits:
            issues.append('導体または基板が試料ROIに干渉する可能性があります: '+', '.join(roi_hits[:8]))

    all_bounds = [_path_bounds(x['path_m'], x['section']) for x in conductors]
    all_bounds.extend([[s['center_m'][k]-s['size_m'][k]/2 for k in range(3)],
                       [s['center_m'][k]+s['size_m'][k]/2 for k in range(3)]] for s in substrates)
    bounds = [[min(b[0][k] for b in all_bounds) for k in range(3)],
              [max(b[1][k] for b in all_bounds) for k in range(3)]]
    # The planar track lower face is known exactly; a circumcircle preview bound
    # would incorrectly lower a wide horizontal track by half its width.
    minimum_z = base
    return dict(format=FORMAT, model='connected_spiral_routing_preview', units='SI',
                conductors=conductors, terminals=terminals, substrates=substrates,
                topology=dict(nodes=[dict(id=k, position_m=v) for k, v in nodes.items()],
                              edges=edges, ports=['port_1', 'port_2'], connected=len(visited) == len(nodes)),
                bounds_m=bounds, support_plane_z_m=base, highest_finished_solid_z_m=highest,
                center_m=[cx, cy, (bounds[0][2]+bounds[1][2])/2], finished_bodies=finished,
                handles=dict(center_m=[cx, cy, base], inner_radius_m=c['inner_diameter_m']/2,
                             lift_m=c['lift_m']),
                summary=dict(kind=c['kind'], turns=turns, inner_diameter_m=c['inner_diameter_m'],
                             outer_diameter_m=outer_diameter, radial_pitch_m=pitch,
                             minimum_finished_clearance_m=minimum_z-highest,
                             total_conductor_length_m=sum(x['length_m'] for x in conductors),
                             rf_solved=False, **summary_stack),
                validation=dict(status='failed' if issues else 'passed', issues=issues,
                                warnings=warnings, geometry_only=True, rf_solved=False,
                                measurement_verified=False, roi_collision_ids=roi_hits,
                                method='global_support_plane_and_conservative_path_envelopes',
                                limitation='表示用配線・包絡による保守的な検査。製造詳細CAD・絶縁・RF性能の認定ではありません。'),
                display=dict(winding_definition='アルキメデス螺旋の回転角2π×巻数。外径は線幅/束径と巻線間隙から生成。',
                             existing_coating_geometry='保存部品は既存仕上がり外形。既存めっき厚を再加算しない。',
                             thickness_exaggerated=False))
