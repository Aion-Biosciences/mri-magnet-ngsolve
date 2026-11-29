"""Exact per-side magnet-pocket clearance in the model X/Z plane (mm).

Polygon edges are translated along their outward normals and adjacent shifted
lines are intersected (mitered corners). This is not scaling around a center.
Circular pockets keep the center and increase the radius by the clearance.
Only magnet pockets change; yoke outlines and result provenance stay intact.
No Fusion, NGSolve, files, or external geometry libraries are used here.
"""
from __future__ import annotations

import copy
import math


CONTACT_TOLERANCE_MM = 1e-8
_LENGTH_TOLERANCE_MM = 1e-10


class ClearanceError(ValueError):
    """A requested pocket cannot be represented or checked exactly."""


def _finite(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ClearanceError(label + ': 有限の数値を入力してください。')
    try:
        valid = math.isfinite(value)
    except (OverflowError, ValueError):
        valid = False
    if not valid:
        raise ClearanceError(label + ': 有限の数値を入力してください。')
    return float(value)


def _point(value):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ClearanceError('断面座標はX/Zの2成分が必要です。')
    return [_finite(v, '断面座標') for v in value]


def _convex_polygon(value):
    if not isinstance(value, (list, tuple)) or len(value) < 3:
        raise ClearanceError('磁石断面には3点以上の頂点が必要です。')
    points = [_point(p) for p in value]
    x0, z0 = points[0]
    area2 = sum((a[0]-x0)*(b[1]-z0)-(b[0]-x0)*(a[1]-z0)
                for a, b in zip(points, points[1:]+points[:1]))
    if not math.isfinite(area2) or abs(area2) <= _LENGTH_TOLERANCE_MM**2:
        raise ClearanceError('磁石断面の面積がゼロまたは数値範囲外です。')
    orientation = 1 if area2 > 0 else -1
    normals = []
    for a, b in zip(points, points[1:]+points[:1]):
        dx, dz = b[0]-a[0], b[1]-a[1]
        length = math.hypot(dx, dz)
        if not math.isfinite(length) or length <= _LENGTH_TOLERANCE_MM:
            raise ClearanceError('磁石断面に長さゼロまたは不正な辺があります。')
        nx, nz = orientation*dz/length, -orientation*dx/length
        # Every vertex must lie in the interior half-plane of every edge.
        # This also rejects self-crossing/star polygons, not just concavity.
        if any((p[0]-a[0])*nx+(p[1]-a[1])*nz > CONTACT_TOLERANCE_MM for p in points):
            raise ClearanceError('クリアランスには凸多角形または円の磁石断面を使用してください。凹形状・自己交差は未対応です。')
        normals.append((nx, nz))
    return points, normals


def _inflate_polygon(points, clearance):
    points, normals = _convex_polygon(points)
    expanded = []
    for i, point in enumerate(points):
        previous, following = normals[i-1], normals[i]
        denominator = 1+previous[0]*following[0]+previous[1]*following[1]
        if denominator <= 1e-12:
            raise ClearanceError('磁石断面の角が鋭すぎるため、正確なクリアランス輪郭を作成できません。')
        # Solution of n_previous·delta = n_following·delta = clearance.
        expanded.append([point[k]+clearance*(previous[k]+following[k])/denominator for k in (0, 1)])
    if any(not math.isfinite(v) for p in expanded for v in p):
        raise ClearanceError('クリアランス輪郭が数値範囲外です。')
    _convex_polygon(expanded)
    for i, (point, normal) in enumerate(zip(points, normals)):
        for shifted in (expanded[i], expanded[(i+1) % len(expanded)]):
            measured = (shifted[0]-point[0])*normal[0]+(shifted[1]-point[1])*normal[1]
            if abs(measured-clearance) > max(CONTACT_TOLERANCE_MM, clearance*1e-8):
                raise ClearanceError('座標の桁数に対してクリアランスが小さすぎるため、指定精度で輪郭を作成できません。')
    return expanded


def _circle(primitive):
    center = _point(primitive.get('center'))
    radius = _finite(primitive.get('radius'), '磁石の半径')
    if radius <= 0:
        raise ClearanceError('磁石の半径は0より大きい値が必要です。')
    return center, radius


def apply_clearance(plan, clearance_mm):
    """Return an independent plan with expanded magnet pockets.

    Clearance is PER SIDE, in mm: a 5 mm square becomes 5+2*c mm on each
    side; a circle gains 2*c in diameter. Mitered polygon corners preserve
    parallel faces. Positive clearance currently requires one convex polygon
    or one circle per magnet. A zero clearance preserves all existing shapes.
    """
    clearance = _finite(clearance_mm, '片側クリアランス [mm]')
    if clearance < 0:
        raise ClearanceError('片側クリアランスは0以上にしてください。')
    if not math.isfinite(2*clearance):
        raise ClearanceError('片側クリアランスが数値範囲外です。')
    if not isinstance(plan, dict) or not isinstance(plan.get('bodies'), list):
        raise ClearanceError('断面の部品一覧がありません。')
    result = copy.deepcopy(plan)
    changed = []
    count = 0
    for body in result['bodies']:
        if body.get('role') != 'magnet':
            continue
        count += 1
        if clearance == 0:
            continue
        primitives = body.get('primitives')
        if not isinstance(primitives, list) or len(primitives) != 1:
            raise ClearanceError(f"{body.get('id', '磁石')}: 結合された磁石形状へのクリアランスは未対応です。")
        primitive = primitives[0]
        nominal = copy.deepcopy(primitives)
        if primitive.get('kind') == 'polygon':
            primitive['points'] = _inflate_polygon(primitive.get('points'), clearance)
        elif primitive.get('kind') == 'circle':
            _, radius = _circle(primitive)
            enlarged = radius+clearance
            if not math.isfinite(enlarged):
                raise ClearanceError('クリアランスを加えた半径が数値範囲外です。')
            primitive['radius'] = enlarged
        else:
            raise ClearanceError(f"{body.get('id', '磁石')}: この磁石断面へのクリアランスは未対応です。凸多角形または円を使用してください。")
        body['nominal_primitives'] = nominal
        body['clearance_mm'] = clearance
        changed.append(body['id'])
    result['clearance_mm'] = clearance
    result['clearance_convention'] = 'per_side_outward'
    result['dimension_increase_mm'] = 2*clearance
    result['magnet_outline_count'] = count
    result['clearance_applied_body_ids'] = changed
    return result


def _projection(points, normal):
    projected = [p[0]*normal[0]+p[1]*normal[1] for p in points]
    return min(projected), max(projected)


def _polygons_overlap(first, second):
    a, an = _convex_polygon(first['points'])
    b, bn = _convex_polygon(second['points'])
    for axis in an+bn:
        alo, ahi = _projection(a, axis)
        blo, bhi = _projection(b, axis)
        if ahi < blo-CONTACT_TOLERANCE_MM or bhi < alo-CONTACT_TOLERANCE_MM:
            return False
    return True


def _point_segment_distance(point, first, second):
    dx, dz = second[0]-first[0], second[1]-first[1]
    denominator = dx*dx+dz*dz
    t = max(0., min(1., ((point[0]-first[0])*dx+(point[1]-first[1])*dz)/denominator))
    return math.hypot(point[0]-first[0]-t*dx, point[1]-first[1]-t*dz)


def _circle_polygon_overlap(circle, polygon):
    center, radius = _circle(circle)
    points, normals = _convex_polygon(polygon['points'])
    inside = all((center[0]-p[0])*n[0]+(center[1]-p[1])*n[1] <= CONTACT_TOLERANCE_MM
                 for p, n in zip(points, normals))
    if inside:
        return True
    return any(_point_segment_distance(center, a, b) <= radius+CONTACT_TOLERANCE_MM
               for a, b in zip(points, points[1:]+points[:1]))


def _overlap(first, second):
    kinds = first.get('kind'), second.get('kind')
    if kinds == ('circle', 'circle'):
        a, ar = _circle(first)
        b, br = _circle(second)
        return math.dist(a, b) <= ar+br+CONTACT_TOLERANCE_MM
    if kinds == ('polygon', 'polygon'):
        return _polygons_overlap(first, second)
    if kinds == ('circle', 'polygon'):
        return _circle_polygon_overlap(first, second)
    if kinds == ('polygon', 'circle'):
        return _circle_polygon_overlap(second, first)
    raise ClearanceError('磁石穴の重なり確認は凸多角形・円の断面に対応しています。')


def find_pocket_conflicts(plan):
    """Return sorted body-ID pairs whose magnet pockets overlap or touch.

    Contact includes an absolute numerical tolerance of 1e-8 mm. Yokes are
    excluded. Composite pockets composed of convex polygons/circles can be
    checked pairwise, but unsupported shapes are rejected explicitly.
    """
    magnets = [body for body in plan['bodies'] if body.get('role') == 'magnet']
    # Validate every pocket, even if it has no neighbor to compare against.
    for body in magnets:
        primitives = body.get('primitives')
        if not isinstance(primitives, list) or not primitives:
            raise ClearanceError('磁石穴の断面がありません。')
        for primitive in primitives:
            if primitive.get('kind') == 'polygon':
                _convex_polygon(primitive.get('points'))
            elif primitive.get('kind') == 'circle':
                _circle(primitive)
            else:
                raise ClearanceError('磁石穴の重なり確認は凸多角形・円の断面に対応しています。')
    conflicts = set()
    for i, first in enumerate(magnets):
        for second in magnets[i+1:]:
            if any(_overlap(a, b) for a in first['primitives'] for b in second['primitives']):
                conflicts.add(tuple(sorted((first['id'], second['id']))))
    return sorted(conflicts)
