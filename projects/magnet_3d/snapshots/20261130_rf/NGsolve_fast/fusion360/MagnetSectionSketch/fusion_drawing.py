"""Create exact native Fusion sketches from a validated millimetre section plan.

Only the Fusion API and the Python standard library are used.  Temporary planar
BRep unions remove support-part seams without adding construction solids to the
design. Magnet contours can share one sketch; yoke references remain separate.

Autodesk references (also checked against the installed Python API):
https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/Units_UM.htm
https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_TemporaryBRepManager_createWireFromCurves.htm
https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_TemporaryBRepManager_createFaceFromPlanarWires.htm
https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_TemporaryBRepManager_booleanOperation.htm
https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_Sketch_modelToSketchSpace.htm
"""
from __future__ import annotations

import json
import math
from uuid import uuid4

import adsk.core
import adsk.fusion


MM_TO_CM = 0.1
LENGTH_TOL_CM = 1e-7
ATTR_GROUP = 'MagnetSectionSketch'


class DrawingError(ValueError):
    """The exact section could not be reproduced safely in Fusion."""


def _point(xz, depth_mm):
    return adsk.core.Point3D.create(xz[0]*MM_TO_CM, depth_mm*MM_TO_CM,
                                   xz[1]*MM_TO_CM)


def _line(a, b, depth_mm):
    return adsk.core.Line3D.create(_point(a, depth_mm), _point(b, depth_mm))


def _primitive_curves(primitive, depth_mm):
    kind = primitive['kind']
    if kind == 'polygon':
        points = list(primitive['points'])
        area2 = sum(a[0]*b[1]-b[0]*a[1]
                    for a, b in zip(points, points[1:]+points[:1]))
        if area2 < 0:
            points.reverse()
        return [_line(a, b, depth_mm)
                for a, b in zip(points, points[1:]+points[:1])]
    if kind == 'circle':
        return [adsk.core.Circle3D.createByCenter(
            _point(primitive['center'], depth_mm),
            adsk.core.Vector3D.create(0, -1, 0), primitive['radius']*MM_TO_CM)]
    if kind != 'arc_support':
        raise DrawingError('未対応の断面形状です: '+str(kind))

    pivot = primitive['pivot']
    side, radius = primitive['side'], primitive['radius']
    thickness, alpha = primitive['thickness'], primitive['alpha_rad']
    beta = math.asin(min(1., thickness/radius))

    def at(x, z):
        return [pivot[0]+side*x, pivot[1]+z]

    start = at(0, 0)
    top = at(radius*math.cos(alpha), -radius*math.sin(alpha))
    mid = at(radius*math.cos((alpha+beta)/2), -radius*math.sin((alpha+beta)/2))
    end = at(radius*math.cos(beta), -min(thickness, radius))
    if thickness >= radius:
        end = at(0, -radius)
    bottom = at(0, -thickness)
    # Orient all planar wires consistently: positive signed area in X/Z.
    if side == 1:
        curves = [_line(start, end if thickness >= radius else bottom, depth_mm)]
        if thickness < radius:
            curves.append(_line(bottom, end, depth_mm))
        curves.append(adsk.core.Arc3D.createByThreePoints(
            _point(end, depth_mm), _point(mid, depth_mm), _point(top, depth_mm)))
        curves.append(_line(top, start, depth_mm))
    else:
        curves = [_line(start, top, depth_mm), adsk.core.Arc3D.createByThreePoints(
            _point(top, depth_mm), _point(mid, depth_mm), _point(end, depth_mm))]
        if thickness < radius:
            curves.extend([_line(end, bottom, depth_mm), _line(bottom, start, depth_mm)])
        else:
            curves.append(_line(end, start, depth_mm))
    return curves


def _face(manager, primitive, depth_mm):
    curves = _primitive_curves(primitive, depth_mm)
    if not curves or any(curve is None for curve in curves):
        raise DrawingError('断面の解析曲線を生成できませんでした。')
    wire_result = manager.createWireFromCurves(curves)
    # Python returns the body and output edgeMap (the type stub only annotates
    # the body).  Accept the direct-body form for API wrappers that omit outputs.
    wire = wire_result[0] if isinstance(wire_result, (tuple, list)) else wire_result
    if wire is None:
        raise DrawingError('断面の閉じたワイヤを生成できませんでした。')
    face = manager.createFaceFromPlanarWires([wire])
    if face is None or face.faces.count == 0:
        raise DrawingError('断面の平面領域を生成できませんでした。')
    return face


def _apart(first, second):
    a, b = first.boundingBox, second.boundingBox
    return (a.maxPoint.x < b.minPoint.x-LENGTH_TOL_CM or
            b.maxPoint.x < a.minPoint.x-LENGTH_TOL_CM or
            a.maxPoint.z < b.minPoint.z-LENGTH_TOL_CM or
            b.maxPoint.z < a.minPoint.z-LENGTH_TOL_CM)


def _union_faces(manager, primitives, depth_mm):
    """Keep disjoint islands; touching/overlapping parts must really union."""
    pieces = []
    for primitive in primitives:
        current = _face(manager, primitive, depth_mm)
        index = 0
        while index < len(pieces):
            previous = pieces[index]
            if _apart(previous, current):
                index += 1
                continue
            candidate = manager.copy(previous)
            if not candidate or not manager.booleanOperation(
                    candidate, current, adsk.fusion.BooleanTypes.UnionBooleanType):
                raise DrawingError('ヨーク断面の結合に失敗しました。内部境界を残した代替形状は作成しません。')
            current = candidate
            pieces.pop(index)
            # A new bridge may now touch an island skipped earlier.
            index = 0
        pieces.append(current)
    return pieces


def _edge_points(edge):
    evaluator = edge.evaluator
    ok, low, high = evaluator.getParameterExtents()
    if not ok or not math.isfinite(low) or not math.isfinite(high):
        raise DrawingError('断面辺の有限なパラメータ区間を取得できませんでした。')
    points = []
    for parameter in (low, (low+high)/2, high):
        ok, point = evaluator.getPointAtParameter(parameter)
        if not ok or point is None:
            raise DrawingError('断面辺の座標を取得できませんでした。')
        points.append(point)
    return points


def _sketch_point(sketch, point):
    converted = sketch.modelToSketchSpace(point)
    if converted is None or abs(converted.z) > LENGTH_TOL_CM:
        raise DrawingError('断面座標が作成したスケッチ平面と一致しません。')
    result = adsk.core.Point3D.create(converted.x, converted.y, 0)
    round_trip = sketch.sketchToModelSpace(result)
    if round_trip is None or round_trip.distanceTo(point) > LENGTH_TOL_CM:
        raise DrawingError('スケッチ座標の変換が元のXYZ座標を保持していません。')
    return result


def _placement_error(curve, edge):
    """Verify placement after Fusion's solver, not just equal curve lengths."""
    expected = _edge_points(edge)
    target = curve.worldGeometry
    source = edge.geometry
    full_circle = (source.objectType in (adsk.core.Circle3D.classType(), adsk.core.Arc3D.classType())
                   and expected[0].distanceTo(expected[2]) <= LENGTH_TOL_CM
                   and abs(edge.length-2*math.pi*source.radius) <= max(LENGTH_TOL_CM, edge.length*1e-8))
    if full_circle:
        if target.objectType != adsk.core.Circle3D.classType():
            raise DrawingError('保存された円がFusionで円になっていません。')
        normal_error = abs(abs(source.normal.dotProduct(target.normal))-1.)*source.radius
        return max(source.center.distanceTo(target.center), abs(source.radius-target.radius), normal_error)
    ok, low, high = target.evaluator.getParameterExtents()
    if not ok:
        raise DrawingError('作成した曲線の座標を検証できませんでした。')
    actual = []
    for parameter in (low, (low+high)/2, high):
        ok, point = target.evaluator.getPointAtParameter(parameter)
        if not ok or point is None:
            raise DrawingError('作成した曲線上の座標を検証できませんでした。')
        actual.append(point)
    # Sketch arcs are always counterclockwise, and may reverse source ends.
    same = max(expected[0].distanceTo(actual[0]), expected[2].distanceTo(actual[2]))
    reverse = max(expected[0].distanceTo(actual[2]), expected[2].distanceTo(actual[0]))
    return max(min(same, reverse), expected[1].distanceTo(actual[1]))


def _draw_edge(sketch, edge):
    first, middle, last = _edge_points(edge)
    geometry = edge.geometry
    if geometry.objectType == adsk.core.Line3D.classType():
        created = sketch.sketchCurves.sketchLines.addByTwoPoints(
            _sketch_point(sketch, first), _sketch_point(sketch, last))
    elif geometry.objectType in (adsk.core.Circle3D.classType(), adsk.core.Arc3D.classType()):
        closed = first.distanceTo(last) <= LENGTH_TOL_CM
        if closed and abs(edge.length-2*math.pi*geometry.radius) <= max(LENGTH_TOL_CM, edge.length*1e-8):
            created = sketch.sketchCurves.sketchCircles.addByCenterRadius(
                _sketch_point(sketch, geometry.center), geometry.radius)
        else:
            created = sketch.sketchCurves.sketchArcs.addByThreePoints(
                _sketch_point(sketch, first), _sketch_point(sketch, middle),
                _sketch_point(sketch, last))
    else:
        raise DrawingError('直線・円・円弧以外の断面辺が現れました: '+str(geometry.objectType))
    if created is None:
        raise DrawingError('Fusionのスケッチ曲線を作成できませんでした。')
    return created


def _section_plane(component, depth_mm, created_planes=None):
    base = component.xZConstructionPlane
    if abs(depth_mm*MM_TO_CM-base.geometry.origin.y) <= LENGTH_TOL_CM:
        return base
    normal_y = base.geometry.normal.y
    if abs(abs(normal_y)-1.) > 1e-10:
        raise DrawingError('XZ基準平面の法線がY方向ではありません。')
    offset_cm = (depth_mm*MM_TO_CM-base.geometry.origin.y)/normal_y
    plane_input = component.constructionPlanes.createInput()
    if not plane_input.setByOffset(base, adsk.core.ValueInput.createByReal(offset_cm)):
        raise DrawingError('奥行位置の平面を定義できませんでした。')
    plane = component.constructionPlanes.add(plane_input)
    if plane is not None and created_planes is not None:
        # Track ownership before any validation or property assignment can fail.
        created_planes.append(plane)
    if plane is None or abs(plane.geometry.origin.y-depth_mm*MM_TO_CM) > LENGTH_TOL_CM:
        raise DrawingError('作成した断面平面のY座標が指定値と一致しません。')
    plane.name = f'断面 Y={depth_mm:g} mm'
    plane.isLightBulbOn = False
    return plane


def design_placement(design):
    """Use the existing root for Part intent, a child only for Hybrid/legacy.

    A pure Assembly permits external components only; importing there would
    require an unrelated cloud-document workflow. Never change document intent
    or history to get around that restriction.
    https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/DesignIntent_UM.htm
    """
    if design is None:
        raise DrawingError('デザインのドキュメントを開いてください。')
    intent_types = getattr(adsk.fusion, 'DesignIntentTypes', None)
    intent = getattr(design, 'designIntent', None)
    if intent is None or intent_types is None:  # Pre-2026 API: hybrid behavior.
        return 'new_component'
    if intent == intent_types.PartDesignIntentType:
        return 'part_root'
    if intent == intent_types.HybridDesignIntentType:
        return 'new_component'
    if intent == intent_types.AssemblyDesignIntentType:
        raise DrawingError('純粋なアセンブリには直接スケッチを作成できません。'
                           'パーツまたはハイブリッドのドキュメントを開いて実行してください。')
    raise DrawingError('対応していないドキュメント種別です。パーツまたはハイブリッドを使用してください。')


def cleanup_section(created):
    """Remove only objects owned by this import, never an existing root.

    Also used by the optional native smoke script. The command transaction
    remains the final fallback if Fusion rejects cleanup of a newly added item.
    """
    occurrence = created.get('occurrence')
    if occurrence is not None:
        owned = [occurrence]
    else:
        planes = created.get('created_planes')
        if planes is None:
            planes = [created['created_plane']] if created.get('created_plane') is not None else []
        owned = list(reversed(created.get('sketches', []))) + list(reversed(planes))
    errors = []
    for entity in owned:
        try:
            if entity.isValid and entity.deleteMe() is False:
                errors.append('作成した項目を削除できませんでした。')
        except Exception as exc:
            errors.append(str(exc))
    if errors:
        raise DrawingError('追加した断面の取消に失敗しました: '+' / '.join(errors))


def build_section(design, plan, separate=True, fixed=True):
    """Add native sketches to Part root or a new Hybrid child component.

    separate=False combines all magnet loops in one sketch (GUI default).
    Yokes stay in separate sketches. Geometry already includes the clearance
    from apply_clearance; this layer draws the supplied dimensions exactly.

    On failure only this import's new occurrence or sketches/offset plane are
    deleted. Existing root names, attributes, geometry and history are untouched.
    Returned occurrence/component/sketch handles are live Fusion objects;
    body_reports and the other scalar fields can be serialized as a smoke report.
    """
    if design is None or not plan.get('bodies'):
        raise DrawingError('作成する断面がありません。')
    placement = design_placement(design)
    depth_mm = float(plan['depth_mm'])
    if not math.isfinite(depth_mm):
        raise DrawingError('奥行座標には有限の数値が必要です。')
    manager = adsk.fusion.TemporaryBRepManager.get()
    # Compute exact sheet unions before making any persistent document change.
    prepared = [(body, _union_faces(manager, body['primitives'], depth_mm))
                for body in plan['bodies']]
    if separate:
        groups = [[item] for item in prepared]
    else:
        magnets = [item for item in prepared if item[0].get('role') == 'magnet']
        groups = ([magnets] if magnets else []) + [[item] for item in prepared if item[0].get('role') != 'magnet']
    occurrence = None
    sketches, created_planes, reports, sketch_reports = [], [], [], []
    clearance_mm = float(plan.get('clearance_mm', 0))
    if not math.isfinite(clearance_mm) or clearance_mm < 0:
        raise DrawingError('片側クリアランスは0以上の有限値にしてください。')
    import_id = uuid4().hex
    result_id = str(plan.get('source', {}).get('result_id', ''))
    provenance = json.dumps(plan.get('source', {}), ensure_ascii=False, allow_nan=False)
    def record_source(entity):
        entity.attributes.add(ATTR_GROUP, 'import_id', import_id)
        entity.attributes.add(ATTR_GROUP, 'depth_mm', format(depth_mm, '.17g'))
        entity.attributes.add(ATTR_GROUP, 'coordinate_system', 'Original model XYZ; Y is depth; API centimetres')
        entity.attributes.add(ATTR_GROUP, 'source', provenance)
        entity.attributes.add(ATTR_GROUP, 'clearance_mm', format(clearance_mm, '.17g'))
        entity.attributes.add(ATTR_GROUP, 'clearance_convention', 'per_side_outward_magnets_only')
    try:
        component = design.rootComponent
        if placement == 'new_component':
            occurrence = component.occurrences.addNewComponent(adsk.core.Matrix3D.create())
            component = occurrence.component
            component.name = f'Magnet section Y={depth_mm:g} mm' + (f' · {result_id}' if result_id else '')
            record_source(component)
        plane = _section_plane(component, depth_mm, created_planes)
        for created_plane in created_planes:
            created_plane.name += f' · {import_id[:8]}'
            record_source(created_plane)
        for group in groups:
            body_ids = [body['id'] for body, _ in group]
            role = group[0][0].get('role', '')
            grouped_magnets = not separate and role == 'magnet'
            sketch = component.sketches.add(plane)
            if sketch is None:
                raise DrawingError('スケッチを作成できませんでした: '+', '.join(body_ids))
            sketches.append(sketch)
            label = (f'磁石の嵌め込み穴（{len(group)}個・片側 {clearance_mm:g} mm）' if grouped_magnets
                     else group[0][0].get('name') or body_ids[0])
            sketch.name = f'{label} · Y={depth_mm:g} mm'
            if placement == 'part_root':
                sketch.name += f' · {import_id[:8]}'
            record_source(sketch)
            sketch.attributes.add(ATTR_GROUP, 'clearance_mm', format(clearance_mm if role == 'magnet' else 0, '.17g'))
            sketch.attributes.add(ATTR_GROUP, 'body_ids', json.dumps(body_ids, ensure_ascii=False))
            if len(body_ids) == 1:
                sketch.attributes.add(ATTR_GROUP, 'body_id', str(body_ids[0]))
            sketch.attributes.add(ATTR_GROUP, 'role', str(role))
            created_by_body = []
            sketch.isComputeDeferred = True
            try:
                for body, pieces in group:
                    boundaries = [edge for piece in pieces for edge in piece.edges if edge.faces.count == 1]
                    if not boundaries:
                        raise DrawingError('部品の外周線を取得できませんでした: '+body['id'])
                    curves = []
                    for edge in boundaries:
                        curve = _draw_edge(sketch, edge)
                        curves.append(curve)
                        # Preserve source identity even when all magnet loops
                        # share one sketch; never union distinct magnet holes.
                        attrs = getattr(curve, 'attributes', None)
                        if attrs is not None:
                            attrs.add(ATTR_GROUP, 'body_id', str(body['id']))
                            attrs.add(ATTR_GROUP, 'import_id', import_id)
                            attrs.add(ATTR_GROUP, 'clearance_mm', format(clearance_mm if body.get('role') == 'magnet' else 0, '.17g'))
                    created_by_body.append((body, pieces, boundaries, curves))
                if fixed:
                    for _, _, _, curves in created_by_body:
                        for curve in curves:
                            curve.isFixed = True
            finally:
                sketch.isComputeDeferred = False
            if sketch.profiles.count == 0:
                raise DrawingError('閉じたスケッチ領域を生成できませんでした: '+', '.join(body_ids))
            if grouped_magnets and all(len(body['primitives']) == 1 and body['primitives'][0]['kind'] in ('polygon', 'circle') for body, _ in group):
                if sketch.profiles.count != len(group):
                    raise DrawingError('磁石ごとの独立した穴領域を作成できませんでした。クリアランスと穴同士の接触を確認してください。')
            group_reports = []
            for body, pieces, boundaries, curves in created_by_body:
                max_error_cm = max(abs(curve.length-edge.length) for curve, edge in zip(curves, boundaries))
                if any(abs(curve.length-edge.length) > max(LENGTH_TOL_CM, edge.length*1e-8)
                       for curve, edge in zip(curves, boundaries)):
                    raise DrawingError('作成した曲線長と指定断面が一致しません: '+body['id'])
                max_position_error_cm = max(_placement_error(curve, edge) for curve, edge in zip(curves, boundaries))
                if max_position_error_cm > LENGTH_TOL_CM:
                    raise DrawingError('作成した曲線のXYZ座標が指定断面と一致しません: '+body['id'])
                report = dict(body_id=body['id'], role=body.get('role', ''),
                              curve_count=len(curves), profile_count=sketch.profiles.count if len(group) == 1 else None,
                              source_area_mm2=sum(face.area for piece in pieces for face in piece.faces)*100,
                              max_curve_length_error_mm=max_error_cm*10,
                              max_position_error_mm=max_position_error_cm*10,
                              clearance_mm=clearance_mm if body.get('role') == 'magnet' else 0,
                              fixed=bool(fixed))
                group_reports.append(report)
                reports.append(report)
            sketch_report = dict(body_ids=body_ids, role=role, curve_count=sum(r['curve_count'] for r in group_reports),
                                 profile_count=sketch.profiles.count, clearance_mm=clearance_mm if role == 'magnet' else 0,
                                 body_reports=group_reports)
            sketch.attributes.add(ATTR_GROUP, 'verification', json.dumps(sketch_report, ensure_ascii=False))
            sketch_reports.append(sketch_report)
        return dict(occurrence=occurrence, component=component, sketches=sketches,
                    sketch_count=len(sketches), curve_count=sum(r['curve_count'] for r in reports),
                    depth_mm=depth_mm, body_reports=reports, placement=placement, import_id=import_id,
                    created_plane=created_planes[0] if created_planes else None, created_planes=created_planes,
                    sketch_reports=sketch_reports, clearance_mm=clearance_mm,
                    magnet_count=sum(body.get('role') == 'magnet' for body, _ in prepared),
                    magnet_sketch_count=sum(r['role'] == 'magnet' for r in sketch_reports))
    except Exception as exc:
        try:
            cleanup_section(dict(occurrence=occurrence, sketches=sketches, created_planes=created_planes))
        except Exception as cleanup_error:
            raise DrawingError(f'{exc}\n{cleanup_error}') from exc
        raise
