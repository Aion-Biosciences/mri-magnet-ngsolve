"""Analytic sections of saved permanent-magnet geometry, without CAD or FEM.

Straight edges and cylinder chords use the saved double-precision coordinates.
Circular XZ outlines are sampled only for display, with a stated chord error.
The entire optional overlay is unavailable if any magnet cannot be interpreted;
partial geometry must never look like a complete saved section.
"""
from __future__ import annotations

import json
import math

MAX_OUTLINE_BYTES = 100_000
MAX_POINTS = 5_000
MAX_POLYGON_VERTICES = 512
CIRCLE_SAGITTA_MM = .002


def unavailable(reason):
    return dict(status="unavailable", source="saved_case", items=[], reason=str(reason)[:500])


def _number(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label}: 有限の数値が必要です。")
    return float(value)


def _pair(value, label):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{label}: 2成分が必要です。")
    return [_number(x, label) for x in value]


def _cross(a, b, p):
    return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])


def _on_edge(a, b, p):
    return (_cross(a, b, p) == 0 and min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
            and min(a[1], b[1]) <= p[1] <= max(a[1], b[1]))


def _edges_intersect(a, b, c, d):
    ab_c, ab_d, cd_a, cd_b = _cross(a, b, c), _cross(a, b, d), _cross(c, d, a), _cross(c, d, b)
    return ((ab_c*ab_d < 0 and cd_a*cd_b < 0)
            or _on_edge(a, b, c) or _on_edge(a, b, d)
            or _on_edge(c, d, a) or _on_edge(c, d, b))


def _polygon(value):
    if not isinstance(value, (list, tuple)) or not 3 <= len(value) <= MAX_POLYGON_VERTICES:
        raise ValueError("prism: 頂点数が対応範囲外です。")
    points = [_pair(p, "prism頂点") for p in value]
    if points[-1] == points[0]:
        points.pop()
    if len(points) < 3:
        raise ValueError("prism: 面積のある多角形が必要です。")
    edges = list(zip(points, points[1:]+points[:1]))
    area = math.fsum(a[0]*b[1]-b[0]*a[1] for a, b in edges)
    if not math.isfinite(area) or area == 0 or any(a == b for a, b in edges):
        raise ValueError("prism: 退化した多角形には対応していません。")
    for i, (a, b) in enumerate(edges):
        for j in range(i+1, len(edges)):
            if j == i+1 or (i == 0 and j == len(edges)-1):
                continue
            if _edges_intersect(a, b, *edges[j]):
                raise ValueError("prism: 自己交差する多角形には対応していません。")
    return points


def _inside(points, p):
    inside = False
    for a, b in zip(points, points[1:]+points[:1]):
        if _on_edge(a, b, p):
            return True
        if (a[1] > p[1]) != (b[1] > p[1]):
            x = a[0]+(p[1]-a[1])*(b[0]-a[0])/(b[1]-a[1])
            if p[0] < x:
                inside = not inside
    return inside


def _line_intervals(points, fixed_index, fixed):
    """Closed polygon ∩ axis line, including boundary edges and isolated tips."""
    varying = 1-fixed_index
    cuts = set()
    for a, b in zip(points, points[1:]+points[:1]):
        if a[fixed_index] == fixed:
            cuts.add(a[varying])
        if b[fixed_index] == fixed:
            cuts.add(b[varying])
        if min(a[fixed_index], b[fixed_index]) < fixed < max(a[fixed_index], b[fixed_index]):
            fraction = (fixed-a[fixed_index])/(b[fixed_index]-a[fixed_index])
            cuts.add(a[varying]+fraction*(b[varying]-a[varying]))
    cuts = sorted(cuts)
    intervals = []
    for lo, hi in zip(cuts, cuts[1:]):
        probe = [0., 0.]
        probe[fixed_index], probe[varying] = fixed, lo+(hi-lo)/2
        if _inside(points, probe):
            if intervals and intervals[-1][1] == lo:
                intervals[-1][1] = hi
            else:
                intervals.append([lo, hi])
    intervals.extend([[cut, cut] for cut in cuts if not any(lo <= cut <= hi for lo, hi in intervals)])
    return sorted(intervals)


def _rectangle(lo, hi, interval, plane):
    ylo, yhi = interval
    if plane == "xy":
        points = [[lo, ylo], [hi, ylo], [hi, yhi], [lo, yhi]]
        tangent = [[lo, ylo], [lo, yhi]]
    else:  # YZ: horizontal Y, vertical Z.
        points = [[ylo, lo], [yhi, lo], [yhi, hi], [ylo, hi]]
        tangent = [[ylo, lo], [yhi, lo]]
    return (tangent, False) if lo == hi else (points, True)


def _section(geometry, plane, fixed):
    kind = geometry.get("kind")
    if kind not in ("prism", "cylinder"):
        raise ValueError(f"保存磁石の形状 {kind!r} の解析断面には対応していません。")
    interval = _pair(geometry.get("y_interval_mm"), "奥行区間")
    if interval[0] >= interval[1]:
        raise ValueError("磁石の奥行区間は正の長さが必要です。")
    polygon = _polygon(geometry.get("vertices_mm")) if kind == "prism" else None
    if kind == "cylinder":
        center = _pair(geometry.get("center_xz_mm"), "円柱中心")
        radius = _number(geometry.get("radius_mm"), "円柱半径")
        if radius <= 0:
            raise ValueError("円柱半径は正である必要があります。")
    if plane == "xz":
        if not interval[0] <= fixed <= interval[1]:
            return [], False
        if polygon is not None:
            return [(polygon, True)], False
        angle = math.acos(max(-1., min(1., 1.-CIRCLE_SAGITTA_MM/radius)))
        count = max(24, math.ceil(math.pi/angle)) if angle else MAX_POINTS+1
        if count > MAX_POINTS:
            raise ValueError("円断面の表示点数が上限を超えています。")
        points = [[center[0]+radius*math.cos(2*math.pi*i/count),
                   center[1]+radius*math.sin(2*math.pi*i/count)] for i in range(count)]
        return [(points, True)], True
    fixed_index = 1 if plane == "xy" else 0
    if polygon is not None:
        intervals = _line_intervals(polygon, fixed_index, fixed)
    else:
        distance = abs(fixed-center[fixed_index])
        if distance > radius:
            return [], False
        # Factored form avoids cancellation in radius**2-distance**2 near tangency.
        half_chord = math.sqrt((radius-distance)*(radius+distance))
        middle = center[1-fixed_index]
        intervals = [[middle-half_chord, middle+half_chord]]
    return [_rectangle(lo, hi, interval, plane) for lo, hi in intervals], False


def saved_magnet_sections(project, field):
    """Return a bounded optional overlay from an authoritative saved project.

    Callers must supply Repository.load_case(case_id), never an edited project.
    This function is pure; it does not import a geometry kernel or modify inputs.
    """
    try:
        axes = (field.get("u_axis"), field.get("v_axis"), field.get("fixed_axis"))
        plane = {("x", "z", "y"): "xz", ("x", "y", "z"): "xy", ("y", "z", "x"): "yz"}.get(axes)
        if plane is None:
            raise ValueError("対応するXZ・XY・YZ断面の座標軸ではありません。")
        fixed = _number(field.get("fixed_mm"), "断面座標")
        items, count, circular = [], 0, False
        bodies = project.get("bodies")
        if not isinstance(bodies, list):
            raise ValueError("元の保存形状に部品一覧がありません。")
        for body in bodies:
            if body.get("role") != "magnet":
                continue
            if not isinstance(body.get("id"), str) or not isinstance(body.get("geometry"), dict):
                raise ValueError("保存磁石の識別子または形状が不正です。")
            sections, sampled_circle = _section(body["geometry"], plane, fixed)
            circular |= sampled_circle
            for points, closed in sections:
                count += len(points)
                if count > MAX_POINTS:
                    raise ValueError("磁石輪郭の表示点数が上限を超えています。")
                items.append(dict(id=body["id"], points_mm=points, closed=closed))
        result = dict(status="available", source="saved_case", items=items)
        if circular:
            result.update(circle_max_sagitta_mm=CIRCLE_SAGITTA_MM,
                          note="円の輪郭のみ表示用に分割しています。最大弦偏差は0.002 mmです。")
        if len(json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")) > MAX_OUTLINE_BYTES:
            raise ValueError("磁石輪郭の転送量が100 KBの表示上限を超えています。")
        return result
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        return unavailable(exc)
