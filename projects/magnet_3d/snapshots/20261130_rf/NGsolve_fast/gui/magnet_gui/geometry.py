"""Pure design edits and OCC clearance checks; never meshes or solves a field.

All CAD coordinates in this module are millimetres.  The public project schema
also uses millimetres; no model-specific runtime module is imported or executed.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import time
from typing import Any


class GeometryError(ValueError):
    """A requested edit cannot be represented by this editor."""


def _finite(value, name="value"):
    value = float(value)
    if not math.isfinite(value):
        raise GeometryError(f"{name}: 有限の数値を入力してください。")
    return value


def _positive(value, name):
    value = _finite(value, name)
    if value <= 0:
        raise GeometryError(f"{name}: 0 より大きい値が必要です。")
    return value


def _integer(value, name):
    value = _finite(value, name)
    if not value.is_integer():
        raise GeometryError(f"{name}: 整数を入力してください。")
    return int(value)


def _vector(value, n, name):
    if not isinstance(value, (list, tuple)) or len(value) != n:
        raise GeometryError(f"{name}: {n} 個の数値が必要です。")
    return [_finite(v, name) for v in value]


def geometry_digest(project):
    data = {k: project.get(k) for k in ("bodies", "contacts", "roi", "constraints", "numerics", "array_recipe", "outer_yoke", "outer_layout")}
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _parts(geometry):
    if geometry.get("kind") == "union":
        for part in geometry.get("parts", []):
            yield from _parts(part)
    else:
        yield geometry


def _validate_polygon(vertices):
    if len(vertices) < 3:
        raise GeometryError("角柱には 3 点以上の断面頂点が必要です。")
    n = len(vertices)
    area = sum(p[0]*q[1]-q[0]*p[1] for p, q in zip(vertices, vertices[1:]+vertices[:1]))/2
    if abs(area) < 1e-10:
        raise GeometryError("断面面積がゼロです。")
    def orient(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def on_segment(a, b, c):
        return abs(orient(a, b, c)) <= 1e-10 and all(min(a[k], b[k])-1e-10 <= c[k] <= max(a[k], b[k])+1e-10 for k in (0, 1))
    for i, a in enumerate(vertices):
        b = vertices[(i+1) % n]
        if math.dist(a, b) < 1e-9:
            raise GeometryError("断面に長さゼロの辺があります。")
        for j in range(i+1, n):
            if j == i+1 or (i == 0 and j == n-1):
                continue
            c, d = vertices[j], vertices[(j+1) % n]
            oa, ob, oc, od = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
            if ((oa*ob < 0 and oc*od < 0) or on_segment(a, b, c) or on_segment(a, b, d)
                    or on_segment(c, d, a) or on_segment(c, d, b)):
                raise GeometryError("断面が自己交差しています。頂点順序を確認してください。")


def geometry_bounds(g):
    """Conservative Cartesian bounds without meshing, including exact arc extrema."""
    kind = g.get("kind", "prism")
    if kind == "union":
        bounds = [geometry_bounds(p) for p in g.get("parts", [])]
        if not bounds:
            raise GeometryError("結合形状に部品がありません。")
        return [[min(b[0][i] for b in bounds) for i in range(3)],
                [max(b[1][i] for b in bounds) for i in range(3)]]
    lo, hi = _vector(g.get("y_interval_mm"), 2, "奥行区間")
    if hi <= lo:
        raise GeometryError("奥行区間の終了値は開始値より大きい必要があります。")
    if kind == "cylinder":
        x, z = _vector(g.get("center_xz_mm"), 2, "円柱中心")
        r = _positive(g.get("radius_mm"), "半径")
        return [[x-r, lo, z-r], [x+r, hi, z+r]]
    if kind == "arc_support":
        r = _positive(g.get("radius_mm"), "円弧半径")
        t = _positive(g.get("thickness_mm"), "ヨーク厚")
        a = _finite(g.get("alpha_rad"), "支持角")
        beta = math.asin(min(1., t/r))
        if not -math.pi/2 < a < beta:
            raise GeometryError("支持角は -90 度より大きく、ヨーク残厚が正になる範囲にしてください。")
        side = _finite(g.get("side", 1), "左右方向")
        if side not in (-1, 1):
            raise GeometryError("円弧の side は -1 または 1 が必要です。")
        pivot = _finite(g.get("pivot_x_mm"), "回転中心")
        z0 = _finite(g.get("z_offset_mm", 0), "ヨーク高さ")
        xs = [pivot, pivot+side*r*math.cos(a), pivot+side*r*math.cos(beta)]
        if a < 0:
            # The arc crosses its widest point at angle zero. Endpoints alone
            # would underbound the circular edge for inward-leaning magnets.
            xs.append(pivot+side*r)
        return [[min(xs), lo, z0-min(t, r)], [max(xs), hi, z0+max(0., -r*math.sin(a))]]
    if kind != "prism":
        raise GeometryError(f"未対応の形状: {kind}")
    vertices = [_vector(p, 2, "断面頂点") for p in g.get("vertices_mm", [])]
    _validate_polygon(vertices)
    return [[min(p[0] for p in vertices), lo, min(p[1] for p in vertices)],
            [max(p[0] for p in vertices), hi, max(p[1] for p in vertices)]]


def body_bounds(body):
    return geometry_bounds(body["geometry"])


def body_center(body):
    g = body["geometry"]
    if g.get("kind") == "prism":
        p = g["vertices_mm"]
        x, z = sum(v[0] for v in p)/len(p), sum(v[1] for v in p)/len(p)
        return [x, sum(g["y_interval_mm"])/2, z]
    bounds = body_bounds(body)
    return [(bounds[0][i]+bounds[1][i])/2 for i in range(3)]


def _bounds_distance(a, b):
    return math.sqrt(sum(max(a[0][i]-b[1][i], b[0][i]-a[1][i], 0.)**2 for i in range(3)))


def _occ_solid(g, occ):
    geometry_bounds(g)  # validate the inputs before entering the native kernel
    kind = g.get("kind", "prism")
    if kind == "union":
        objects = [_occ_solid(p, occ) for p in g["parts"]]
        obj = objects[0]
        for other in objects[1:]:
            obj = obj+other
        return obj
    lo, hi = g["y_interval_mm"]
    if kind == "cylinder":
        x, z = g["center_xz_mm"]
        return occ.Cylinder(occ.Pnt(x, lo, z), occ.Vec(0, 1, 0), g["radius_mm"], hi-lo)
    if kind == "arc_support":
        r, t, a = g["radius_mm"], g["thickness_mm"], g["alpha_rad"]
        beta, side = math.asin(min(1., t/r)), g["side"]
        def p(x, z):
            return occ.Pnt(g["pivot_x_mm"]+side*x, lo, z+g.get("z_offset_mm", 0))
        start = p(0, 0)
        top = p(r*math.cos(a), -r*math.sin(a))
        mid = p(r*math.cos((a+beta)/2), -r*math.sin((a+beta)/2))
        if t >= r:
            # A sector has three edges; extending it down the axis would
            # create an overlapping, zero-area wire. A separate base is used.
            end = p(0, -r)
            edges = [occ.Segment(start, top), occ.ArcOfCircle(top, mid, end), occ.Segment(end, start)]
        else:
            end = p(r*math.cos(beta), -t)
            bottom = p(0, -t)
            edges = [occ.Segment(start, top), occ.ArcOfCircle(top, mid, end),
                     occ.Segment(end, bottom), occ.Segment(bottom, start)]
    else:
        vertices = g["vertices_mm"]
        # Reject self crossings and zero area, which OCC may otherwise repair.
        area = sum(p[0]*q[1]-q[0]*p[1] for p, q in zip(vertices, vertices[1:]+vertices[:1]))/2
        if abs(area) < 1e-10:
            raise GeometryError("断面面積がゼロです。")
        points = [occ.Pnt(x, lo, z) for x, z in vertices]
        edges = [occ.Segment(p, points[(i+1) % len(points)]) for i, p in enumerate(points)]
    return occ.Face(occ.Wire(edges)).Extrude(occ.Vec(0, hi-lo, 0))


def _roi_shape(roi, occ):
    c = _vector(roi.get("center_mm"), 3, "ROI中心")
    dimensions = _vector(roi.get("full_dimensions_mm"), 3, "ROI全寸法")
    kind = roi.get("shape")
    if kind == "ellipsoid":
        axes = [_positive(d, "ROI全寸法")/2 for d in dimensions]
        base = occ.Sphere(occ.Pnt(0, 0, 0), 1)
    elif kind == "ellipse":
        if dimensions[0] <= 0 or dimensions[2] <= 0:
            raise GeometryError("面積ROIの X/Z 全寸法は正にしてください。")
        axes = [dimensions[0]/2, 1., dimensions[2]/2]
        base = occ.Face(occ.Wire([occ.Circle(occ.Pnt(0, 0, 0), occ.Dir(0, 1, 0), 1.)]))
    else:
        raise GeometryError("対応ROIは楕円体または y 一定の面積楕円です。")
    transform = occ.gp_GTrsf([axes[0], 0, 0, 0, axes[1], 0, 0, 0, axes[2]], c)
    return transform(base), [[c[i]-dimensions[i]/2 for i in range(3)],
                             [c[i]+dimensions[i]/2 for i in range(3)]]


def _contact_area(a, b, tolerance):
    area = 0.
    for fa in a.faces:
        for fb in b.faces:
            if fa.Distance(fb) <= tolerance:
                area += sum(abs(f.mass) for f in (fa*fb).faces)
    return float(area)


def _bottom_support_area(body):
    """Area of the bottom edge's extrusion for existing rectangular outer magnets."""
    g = body["geometry"]
    if g.get("kind") != "prism" or len(g.get("vertices_mm", [])) != 4:
        return None
    a, b = _support_edge(body)
    return math.dist(a, b)*(g["y_interval_mm"][1]-g["y_interval_mm"][0])


def _support_edge(body):
    from .outer_magnets import bottom_edge_vertices, OuterMagnetError
    try:
        return bottom_edge_vertices(body)
    except OuterMagnetError:
        # Preserve legacy CAD checks for non-rectangular or ambiguous supports;
        # these shapes are not offered by the new dimension editor.
        p = body["geometry"]["vertices_mm"]
        return min(zip(p, p[1:]+p[:1]), key=lambda edge: (edge[0][1]+edge[1][1])/2)


def _bottom_support_face(body, occ):
    g = body["geometry"]
    if g.get("kind") != "prism" or len(g.get("vertices_mm", [])) != 4:
        return None
    a, b = _support_edge(body)
    lo, hi = g["y_interval_mm"]
    points = [occ.Pnt(a[0], lo, a[1]), occ.Pnt(b[0], lo, b[1]),
              occ.Pnt(b[0], hi, b[1]), occ.Pnt(a[0], hi, a[1])]
    return occ.Face(occ.Wire([occ.Segment(v, points[(i+1) % 4]) for i, v in enumerate(points)]))


def _remaining_yoke(project, trusted_source=None):
    follows = project.get("outer_yoke", {}).get("mode") == "follow"
    fitted = any(g.get("name") == "_fit_base"
                 for b in project.get("bodies", []) if b.get("role") == "yoke"
                 for g in _parts(b["geometry"]))
    if follows or fitted:
        # Fitted geometry must be remeasured, even after follow is switched off.
        # Names select the algorithm only; they never attest a thickness value.
        from .yoke_fit import remaining_yoke_thickness
        fitted_remaining = remaining_yoke_thickness(project)
        if fitted_remaining is not None:
            return fitted_remaining, "current_fitted_yoke_geometry"
        return None, "fitted_yoke_geometry_not_certified"
    vals = []
    for body in project.get("bodies", []):
        if body.get("role") != "yoke":
            continue
        for g in _parts(body["geometry"]):
            if g.get("kind") == "arc_support":
                # An inward-tilted support rises outwards, so its root is the
                # lower endpoint and must remain the residual-thickness bound.
                vals.append(g["thickness_mm"]-g["radius_mm"]*max(0., math.sin(g["alpha_rad"])))
    if vals:
        return min(vals), "current_arc_support_geometry"
    yokes = [b for b in project.get("bodies", []) if b.get("role") == "yoke"]
    if len(yokes) == 1 and yokes[0]["geometry"].get("kind") == "prism":
        # Vertical thickness of a polygonal slab at all breakpoints.  This is
        # the D05 support/flat-bottom definition, not a normal-wall thickness.
        vertices = yokes[0]["geometry"]["vertices_mm"]
        turns = []
        for i in range(len(vertices)):
            a, b, c = vertices[i-1], vertices[i], vertices[(i+1) % len(vertices)]
            cross = (b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])
            if abs(cross) > 1e-10:
                turns.append(cross > 0)
        convex = not turns or all(t == turns[0] for t in turns)
        levels = []
        for x in sorted({v[0] for v in vertices}) if convex else []:
            zs = []
            for a, b in zip(vertices, vertices[1:]+vertices[:1]):
                if abs(b[0]-a[0]) < 1e-12:
                    if abs(x-a[0]) < 1e-10:
                        zs.extend([a[1], b[1]])
                elif min(a[0], b[0])-1e-10 <= x <= max(a[0], b[0])+1e-10:
                    zs.append(a[1]+(x-a[0])*(b[1]-a[1])/(b[0]-a[0]))
            if zs:
                levels.append(max(zs)-min(zs))
        if levels:
            return min(levels), "current_polygon_vertical_thickness"
    # Historical remaining-thickness evidence is valid only for unchanged CAD.
    metadata = (trusted_source or {}).get("metadata", {})
    original = metadata.get("source_snapshot", {})
    solids = {b["id"]: b["geometry"] for b in (trusted_source or {}).get("bodies", [])}
    relevant = [b for b in project.get("bodies", []) if b.get("role") == "yoke" or b["id"].startswith("outer")]
    if relevant and all(solids.get(b["id"]) == b["geometry"] for b in relevant):
        contract = metadata.get("geometry_contract", original.get("geometry_contract", {}))
        if "outer_remaining_steel_mm" in contract:
            return float(contract["outer_remaining_steel_mm"]), "unchanged_imported_geometry_contract"
    # A smaller supported footprint can retain the original conservative bound
    # when every yoke is unchanged. Expanded/moved footprints need new evidence.
    from .outer_magnets import support_is_subset
    old_bodies = {b["id"]: b for b in (trusted_source or {}).get("bodies", [])}
    old_relevant = {bid for bid, b in old_bodies.items() if b.get("role") == "yoke" or bid.startswith("outer")}
    if relevant and {b["id"] for b in relevant} == old_relevant and all(
            solids.get(b["id"]) == b["geometry"] if b.get("role") == "yoke"
            else support_is_subset(b, old_bodies[b["id"]]) for b in relevant):
        contract = metadata.get("geometry_contract", original.get("geometry_contract", {}))
        if "outer_remaining_steel_mm" in contract:
            return float(contract["outer_remaining_steel_mm"]), "unchanged_yoke_with_support_subset_bound"
    return None, "not_available_for_this_geometry"


def check_geometry(project, *, max_pairs=None, trusted_source=None):
    """Exact OCC solids with a conservative AABB broad phase, without a mesh.

    Bounding-box-pruned pairs are explicitly labelled as lower bounds.  The
    reported minimum is exact when every skipped lower bound exceeds that min.
    Unknown checks never receive a green passed state.
    """
    started = time.perf_counter()
    result = dict(status="unknown", method="OCC BRep distance/intersection (mm); conservative AABB broad phase",
                  input_hash=geometry_digest(project), pairs=[], issues=[], warnings=[], checked_pairs=0,
                  broad_phase_pairs=0, minimum_gap_mm=None, minimum_gap_pair=None,
                  tolerances={"distance_mm": 1e-7, "contact_mm": 1e-6, "overlap_mm3": 1e-6}, new_field_solves=0)
    try:
        from netgen import occ
    except ImportError:
        result["issues"].append({"code": "cad_unavailable", "message": "精密CAD検査には既存NGSolve環境が必要です。起動用スクリプトを使用してください。"})
        return result
    try:
        bodies = project.get("bodies", [])
        if not bodies:
            raise GeometryError("部品がありません。")
        if len({b["id"] for b in bodies}) != len(bodies):
            raise GeometryError("部品IDが重複しています。")
        tol, vtol = 1e-7, 1e-6
        required = _finite(project.get("constraints", {}).get("minimum_gap_mm", .5), "最小隙間")
        if required < 0:
            raise GeometryError("最小隙間は0以上にしてください。")
        base_required = required
        pair_requirement = None
        if project.get("array_recipe") is not None:
            from .array_recipe import required_pair_gap
            pair_requirement = required_pair_gap
        bounds = {b["id"]: body_bounds(b) for b in bodies}
        shapes = {b["id"]: _occ_solid(b["geometry"], occ) for b in bodies}
        numerics = project.get("numerics", {})
        extent = numerics.get("extent_mm", numerics.get("extent"))
        if extent is not None and isinstance(extent, (int, float)):
            extent = _positive(extent, "外側領域半幅")
            for body in bodies:
                bb = bounds[body["id"]]
                if any(bb[0][i] <= -extent or bb[1][i] >= extent for i in range(3)):
                    result["issues"].append(dict(code="body_domain", bodies=[body["id"]], message="部品が有限の計算領域の外側境界に接触または領域外にあります。"))
        contacts = {frozenset((c["a"], c["b"])): c for c in project.get("contacts", [])
                    if c.get("type", c.get("kind")) in ("contact", "intended_contact")}
        for body in bodies:
            obj = shapes[body["id"]]
            if len(obj.solids) == 0 or sum(abs(s.mass) for s in obj.solids) <= vtol:
                result["issues"].append(dict(code="invalid_volume", bodies=[body["id"]], message="有効な体積を持たない部品です。"))
            if body.get("role") == "yoke" and len(obj.solids) != 1:
                result["issues"].append(dict(code="disconnected_yoke", bodies=[body["id"]], message="ヨークが単一の連結体になっていません。"))
        minimum = math.inf
        for i, a in enumerate(bodies):
            for b in bodies[i+1:]:
                aid, bid = a["id"], b["id"]
                contact = contacts.get(frozenset((aid, bid)))
                required = pair_requirement(project, a, b) if pair_requirement else base_required
                lower = _bounds_distance(bounds[aid], bounds[bid])
                row = dict(a=aid, b=bid, required_mm=0. if contact else required,
                           distance_mm=None, overlap_mm3=None, lower_bound_mm=lower)
                if max_pairs is not None and result["checked_pairs"] >= max_pairs:
                    row.update(status="unknown", method="not_checked")
                    result["pairs"].append(row)
                    continue
                if not contact and lower >= required+tol and lower > minimum:
                    row.update(status="passed", method="conservative_bound")
                    result["broad_phase_pairs"] += 1
                    result["pairs"].append(row)
                    continue
                sa, sb = shapes[aid], shapes[bid]
                distance = float(sa.Distance(sb))
                overlap = 0.
                if lower <= tol and distance <= tol:
                    overlap = float(sum(abs(s.mass) for s in (sa*sb).solids))
                row.update(distance_mm=distance, overlap_mm3=overlap, method="exact_cad", status="passed")
                result["checked_pairs"] += 1
                if overlap > vtol:
                    row["status"] = "failed"
                    result["issues"].append(dict(code="overlap", bodies=[aid, bid], message=f"部品が {overlap:.6g} mm³ 重なっています。"))
                elif contact:
                    row["contact"] = True
                    contact_tol = min(float(contact.get("tolerance_mm", 1e-6)), 1e-6)
                    if distance > contact_tol:
                        row["status"] = "failed"
                        result["issues"].append(dict(code="contact_lost", bodies=[aid, bid], message=f"指定接触面が {distance:.6g} mm 離れています。"))
                    else:
                        magnet = a if a.get("role") == "magnet" else b
                        support = sb if magnet is a else sa
                        full_support = contact.get("full_support", True)
                        face = _bottom_support_face(magnet, occ) if full_support else None
                        if face is not None:
                            area = _contact_area(face, support, contact_tol)
                            row["contact_face"] = "magnet_bottom_extruded_face"
                        else:
                            area = _contact_area(sa, sb, contact_tol)
                            row["contact_face"] = "all_coincident_faces"
                            if full_support:
                                result["warnings"].append(dict(code="support_face_unknown", bodies=[aid, bid], message="指定支持面を特定できず、全面支持は未判定です。"))
                        row["contact_area_mm2"] = area
                        target = contact.get("area_mm2", contact.get("expected_area_mm2"))
                        if target is None and full_support:
                            target = _bottom_support_area(magnet)
                        row["expected_contact_area_mm2"] = target
                        row["full_support_checked"] = target is not None and face is not None
                        if area <= 1e-8 or (target is not None and area < target*(1-1e-6)-1e-6):
                            row["status"] = "failed"
                            result["issues"].append(dict(code="contact_area", bodies=[aid, bid], message="指定支持面の接触面積が不足しています。点・辺接触は全面支持ではありません。"))
                elif distance < required-tol:
                    row["status"] = "failed"
                    result["issues"].append(dict(code="clearance", bodies=[aid, bid], message=f"隙間 {distance:.6g} mm / 必要 {required:g} mm"))
                if not contact and distance < minimum:
                    minimum = distance
                    result["minimum_gap_pair"] = [aid, bid]
                result["pairs"].append(row)
        result["minimum_gap_mm"] = minimum if math.isfinite(minimum) else None
        if any(p["status"] == "unknown" for p in result["pairs"]):
            result["warnings"].append(dict(code="incomplete_check", message="一部の部品ペアは未検査です。"))

        # Check the complete air ROI, not merely a finite set of sample points.
        roi = project.get("roi")
        roi_result = dict(status="not_defined", method="exact_ellipsoid_or_ellipse_BRep", intersections=[])
        if roi:
            roi_shape, rbounds = _roi_shape(roi, occ)
            roi_result["status"] = "passed"
            for body in bodies:
                if _bounds_distance(rbounds, bounds[body["id"]]) > tol:
                    continue
                distance = float(roi_shape.Distance(shapes[body["id"]]))
                if distance <= tol:
                    roi_result["status"] = "failed"
                    roi_result["intersections"].append(body["id"])
                    result["issues"].append(dict(code="roi_material", bodies=[body["id"]], message="ROIが材料に接触または侵入しています。"))
            if extent is not None and isinstance(extent, (int, float)):
                if any(rbounds[0][i] <= -extent or rbounds[1][i] >= extent for i in range(3)):
                    roi_result["status"] = "failed"
                    result["issues"].append(dict(code="roi_domain", message="ROIが計算領域の外側境界に接触または領域外にあります。"))
        result["roi"] = roi_result
        remaining, method = _remaining_yoke(project, trusted_source)
        result["remaining_yoke_mm"] = remaining
        result["remaining_yoke_method"] = method
        required_yoke = project.get("constraints", {}).get("minimum_yoke_mm")
        if required_yoke is not None and project.get("outer_yoke", {}).get("mode") == "follow":
            from .outer_magnets import normalize_yoke_settings
            required_yoke += normalize_yoke_settings(project["outer_yoke"])["extra_thickness_mm"]
        result["required_yoke_mm"] = required_yoke
        if required_yoke is not None and any(b.get("role") == "yoke" for b in bodies):
            if remaining is None:
                result["warnings"].append(dict(code="remaining_yoke_unknown", message="この形状のヨーク残厚は未判定です。部品間隙の検査とは別に確認してください。"))
            elif remaining < float(required_yoke)-tol:
                result["issues"].append(dict(code="remaining_yoke", message=f"ヨーク残厚 {remaining:.6g} mm / 必要 {required_yoke:g} mm"))
        result["status"] = "failed" if result["issues"] else "unknown" if result["warnings"] else "passed"
        result["scope"] = "現在の配置のみ。全角度・運動軌跡・製造公差・FEM精度の保証ではありません。"
    except Exception as exc:
        result["issues"].append(dict(code="geometry_error", message=str(exc)))
        result["status"] = "failed" if isinstance(exc, (ValueError, KeyError, TypeError)) else "unknown"
    result["elapsed_s"] = time.perf_counter()-started
    return result


def _translate_geometry(g, delta):
    if g.get("kind") == "union":
        for p in g["parts"]:
            _translate_geometry(p, delta)
        if "y_interval_mm" in g:
            g["y_interval_mm"] = [v+delta[1] for v in g["y_interval_mm"]]
        return
    g["y_interval_mm"] = [v+delta[1] for v in g["y_interval_mm"]]
    if g.get("kind") == "cylinder":
        g["center_xz_mm"] = [g["center_xz_mm"][0]+delta[0], g["center_xz_mm"][1]+delta[2]]
    elif g.get("kind") == "arc_support":
        g["pivot_x_mm"] += delta[0]
        g["z_offset_mm"] = g.get("z_offset_mm", 0)+delta[2]
    else:
        g["vertices_mm"] = [[x+delta[0], z+delta[2]] for x, z in g["vertices_mm"]]
        if "center_xz_mm" in g:
            g["center_xz_mm"] = [g["center_xz_mm"][0]+delta[0], g["center_xz_mm"][1]+delta[2]]


def check_rotation_envelope(project, *, trusted_source=None):
    """Sufficient full-turn clearance certificate, never an angle sample test.

    Each editable inner prism is replaced by its circumscribed y-axis cylinder.
    This covers every independent full turn about the current fixed centre.
    A failed envelope is inconclusive about the real shapes, not a collision.
    """
    result = dict(status="unsupported", input_hash=geometry_digest(project), method="circumscribed cylinders + exact CAD distance",
                  scope="現在の中心・奥行・ヨークを固定し、内側磁石を各自の y 軸周りに独立に360度回転。移動、寸法変更、支持面変更は対象外。",
                  rotating_body_count=0, minimum_lower_bound_mm=None, critical_pair=None, new_field_solves=0)
    result["excluded_outer_variables"] = [v["id"] for v in project.get("design_variables", [])
                                           if v.get("kind") == "supported_rotation" and v.get("optimization_enabled")]
    if result["excluded_outer_variables"]:
        result["outer_range_status"] = "range_not_verified"
        result["scope"] += " 外側磁石の最適化角度範囲は未検査です。内側の判定を外側の保証に使用しないでください。"
    expanded = copy.deepcopy(project)
    managed = set(project["array_recipe"]["managed_body_ids"]) if project.get("array_recipe") else None
    for body in expanded.get("bodies", []):
        if managed is not None and body["id"] not in managed:
            continue
        if managed is not None and not body.get("array_shape_variable", False):
            continue
        if body.get("role") != "magnet" or body.get("fixed") or body.get("magnetization", {}).get("mode") != "coupled":
            continue
        if _contact_yoke(expanded, body):
            result["message"] = "支持面と連動する外側回転を含むため、この全角度包絡方式の対象外です。"
            return result
        g = body["geometry"]
        if g.get("kind") == "prism":
            center = body_center(body)
            radius = max(math.hypot(x-center[0], z-center[2]) for x, z in g["vertices_mm"])
            body["geometry"] = dict(kind="cylinder", name=body["id"], center_xz_mm=[center[0], center[2]],
                                    radius_mm=radius, y_interval_mm=list(g["y_interval_mm"]))
        elif g.get("kind") != "cylinder":
            result["message"] = "角柱/円柱以外の回転形状はこの包絡方式の対象外です。"
            return result
        result["rotating_body_count"] += 1
    if result["rotating_body_count"] == 0:
        result["status"] = "not_applicable"
        result["message"] = "全角度の形状回転を検査する内側磁石がありません。"
        return result
    check = check_geometry(expanded, trusted_source=trusted_source)
    # A lower-bound proof does not need the historical yoke-thickness evidence;
    # only clearance, contact, domain containment and full-air ROI are in scope.
    warnings = [w for w in check.get("warnings", []) if w.get("code") != "remaining_yoke_unknown"]
    issues = [i for i in check.get("issues", []) if i.get("code") != "remaining_yoke"]
    result["minimum_lower_bound_mm"] = check.get("minimum_gap_mm")
    result["critical_pair"] = check.get("minimum_gap_pair")
    result["envelope_issues"] = issues
    result["status"] = "certified" if not issues and not warnings and check.get("roi", {}).get("status") == "passed" else "not_certified"
    result["message"] = ("保守包絡でも必要間隙と空気ROIを満たします。各回転角の有限サンプリングによる判定ではありません。"
                         if result["status"] == "certified" else "包絡では保証できません。これは実形状が干渉するという判定ではありません。")
    return result


def _rotate_xz(x, z, angle):
    c, s = math.cos(angle), math.sin(angle)
    return [c*x-s*z, s*x+c*z]


def _rotate_body(body, delta_deg, mode=None):
    mode = mode or body.get("magnetization", {}).get("mode", "coupled")
    if mode == "fixed":
        raise GeometryError("回転方式が固定です。方式を変更してから回転してください。")
    da = math.radians(_finite(delta_deg, "回転角"))
    g = body["geometry"]
    if "shape_angle_rad" not in body:
        if g.get("kind") == "prism":
            v0, v1 = g["vertices_mm"][:2]
            body["shape_angle_rad"] = math.atan2(v1[1]-v0[1], v1[0]-v0[0])
        else:
            body["shape_angle_rad"] = float(g.get("actual_angle_rad", 0.))
    if mode != "magnetization":
        if g.get("kind") == "prism":
            center = body_center(body)
            vertices = []
            for x, z in g["vertices_mm"]:
                xx, zz = _rotate_xz(x-center[0], z-center[2], da)
                vertices.append([xx+center[0], zz+center[2]])
            g["vertices_mm"] = vertices
        elif g.get("kind") == "cylinder":
            pass  # rotating around the circular cylinder's own y axis
        else:
            raise GeometryError("ヨーク/結合形状の剛体回転はこの版では対応していません。")
        shape_angle = float(body.get("shape_angle_rad", g.get("actual_angle_rad", body.get("angle_rad", 0))))+da
        body["shape_angle_rad"] = shape_angle
        g["actual_angle_rad"] = shape_angle
    mag = body.get("magnetization", {})
    if mag and "Br_T" in mag:
        bx, by, bz = mag["Br_T"]
        bx, bz = _rotate_xz(bx, bz, da)
        mag["Br_T"] = [bx, by, bz]
    body["angle_rad"] = float(body.get("angle_rad", 0))+da


def _contact_yoke(project, body):
    for c in project.get("contacts", []):
        if body["id"] in (c.get("a"), c.get("b")):
            other = c["b"] if c["a"] == body["id"] else c["a"]
            yoke = next((b for b in project["bodies"] if b["id"] == other and b.get("role") == "yoke"), None)
            if yoke:
                return yoke
    return None


def _rotate_supported_body(project, body, target_deg):
    yoke = _contact_yoke(project, body)
    if yoke is None:
        return False
    if body.get("magnetization", {}).get("mode") == "magnetization":
        return False
    if body.get("magnetization", {}).get("mode") == "fixed":
        raise GeometryError("回転方式が固定です。方式を一体回転へ変更してください。")
    g = body["geometry"]
    center = body_center(body)
    sign = -1 if center[0] < 0 else 1
    matches = [p for p in _parts(yoke["geometry"]) if p.get("kind") == "arc_support" and p["side"] == sign
               and min(p["y_interval_mm"][1], g["y_interval_mm"][1])-max(p["y_interval_mm"][0], g["y_interval_mm"][0]) > 1e-7]
    if len(matches) != 1 or g.get("kind") != "prism":
        raise GeometryError("この支持面の角度追従編集は未対応です。円弧支持テンプレートを使用してください。")
    support = matches[0]
    target = math.radians(_finite(target_deg, "支持角"))
    previous = support["alpha_rad"]
    support["alpha_rad"] = target
    geometry_bounds(support)  # rejects a negative remaining support thickness
    delta = -support["side"]*(target-previous)
    pivot = [support["pivot_x_mm"], support.get("z_offset_mm", 0)]
    vertices = []
    for x, z in g["vertices_mm"]:
        x, z = _rotate_xz(x-pivot[0], z-pivot[1], delta)
        vertices.append([x+pivot[0], z+pivot[1]])
    g["vertices_mm"] = vertices
    bx, by, bz = body["magnetization"]["Br_T"]
    bx, bz = _rotate_xz(bx, bz, delta)
    body["magnetization"]["Br_T"] = [bx, by, bz]
    body["angle_rad"] = target
    body["angle_convention"] = "support_angle"
    g["actual_angle_rad"] = -support["side"]*target
    body["shape_angle_rad"] = g["actual_angle_rad"]
    return True


def _set_depth(g, depth):
    bounds = geometry_bounds(g)
    center = (bounds[0][1]+bounds[1][1])/2
    old = bounds[1][1]-bounds[0][1]
    for part in _parts(g):
        part["y_interval_mm"] = [center+(v-center)*depth/old for v in part["y_interval_mm"]]
    if g.get("kind") == "union" and "y_interval_mm" in g:
        g["y_interval_mm"] = [center-depth/2, center+depth/2]


def _set_rectangle_size(body, width=None, height=None):
    g = body["geometry"]
    if g.get("kind") != "prism" or len(g["vertices_mm"]) != 4:
        raise GeometryError("幅/高さ編集は4頂点の角柱に対応しています。円柱は半径を使用してください。")
    center = body_center(body)
    edge = [g["vertices_mm"][1][i]-g["vertices_mm"][0][i] for i in (0, 1)]
    angle = math.atan2(edge[1], edge[0])
    local = [_rotate_xz(x-center[0], z-center[2], -angle) for x, z in g["vertices_mm"]]
    old_w = max(p[0] for p in local)-min(p[0] for p in local)
    old_h = max(p[1] for p in local)-min(p[1] for p in local)
    sw, sh = width/old_w if width is not None else 1., height/old_h if height is not None else 1.
    g["vertices_mm"] = []
    for x, z in local:
        x, z = _rotate_xz(x*sw, z*sh, angle)
        g["vertices_mm"].append([x+center[0], z+center[2]])


def _set_yoke_thickness(g, thickness):
    if g.get("kind") == "arc_support":
        g["thickness_mm"] = thickness
        geometry_bounds(g)
        return
    parts = list(_parts(g))
    arcs = [p for p in parts if p.get("kind") == "arc_support"]
    if not arcs:
        raise GeometryError("厚さの専用編集は中央平板と円弧支持からなるヨークに対応します。")
    old = arcs[0]["thickness_mm"]
    z0 = arcs[0].get("z_offset_mm", 0)
    if any(abs(p["thickness_mm"]-old) > 1e-8 or abs(p.get("z_offset_mm", 0)-z0) > 1e-8 for p in arcs):
        raise GeometryError("厚さ/高さが異なる円弧部品の一括変更は対応していません。")
    for p in parts:
        if p.get("kind") == "arc_support":
            p["thickness_mm"] = thickness
        elif p.get("kind") == "prism":
            levels = {round(v[1]-z0, 8) for v in p["vertices_mm"]}
            if levels != {round(-old, 8), 0.}:
                raise GeometryError("スリット等を持つ複雑な結合ヨークの厚さ変更は専用テンプレートが必要です。")
            p["vertices_mm"] = [[x, z0-thickness if abs(z-(z0-old)) < 1e-7 else z] for x, z in p["vertices_mm"]]
        else:
            raise GeometryError("このヨーク部品の厚さ変更は対応していません。")
    geometry_bounds(g)


def _selected(project, command, *, allow_fixed=False):
    ids = command.get("ids", [command["id"]] if "id" in command else [])
    if not ids:
        raise GeometryError("対象部品を選択してください。")
    bodies = {b["id"]: b for b in project["bodies"]}
    if len(set(ids)) != len(ids) or any(i not in bodies for i in ids):
        raise GeometryError("対象部品IDが重複、または存在しません。")
    selected = [bodies[i] for i in ids]
    if not allow_fixed and any(b.get("fixed") for b in selected):
        raise GeometryError("固定された部品を含みます。固定を解除してから編集してください。")
    return selected


def _next_id(project, base):
    existing = {b["id"] for b in project["bodies"]}
    i = 1
    while f"{base}_copy{i}" in existing:
        i += 1
    return f"{base}_copy{i}"


def _detach_groups(project, ids):
    selected = set(ids)
    for body in project["bodies"]:
        if body["id"] in selected:
            body["group_id"] = None
    for var in project.get("design_variables", []):
        var["body_ids"] = [i for i in var.get("body_ids", []) if i not in selected]
    project["design_variables"] = [v for v in project.get("design_variables", []) if v.get("body_ids")]


def _set_body(project, command):
    body = _selected(project, command, allow_fixed=True)[0]
    changes = command.get("changes", {})
    allowed = {"name", "center_mm", "angle_deg", "depth_mm", "width_mm", "height_mm", "radius_mm", "thickness_mm", "mode", "fixed", "Br_T", "material_id", "mu_r"}
    extra = set(changes)-allowed
    if extra:
        raise GeometryError("未対応の編集項目: "+", ".join(sorted(extra)))
    structural = set(changes)-{"name", "fixed"}
    if body.get("fixed") and structural and changes.get("fixed") is not False:
        raise GeometryError("固定を解除してから形状や磁化を編集してください。")
    if "fixed" in changes:
        body["fixed"] = bool(changes["fixed"])
    if "name" in changes:
        body["name"] = str(changes["name"])[:160]
    mag = body.setdefault("magnetization", {})
    if "mode" in changes:
        if changes["mode"] not in ("coupled", "magnetization", "fixed"):
            raise GeometryError("不明な回転方式です。")
        mag["mode"] = changes["mode"]
    if "center_mm" in changes:
        target = _vector(changes["center_mm"], 3, "中心座標")
        center = body_center(body)
        _translate_geometry(body["geometry"], [target[i]-center[i] for i in range(3)])
    if "angle_deg" in changes:
        target = _finite(changes["angle_deg"], "角度")
        if not _rotate_supported_body(project, body, target):
            _rotate_body(body, target-math.degrees(body.get("angle_rad", 0)))
        _detach_groups(project, [body["id"]])
    g = body["geometry"]
    if "depth_mm" in changes:
        _set_depth(g, _positive(changes["depth_mm"], "奥行"))
    if "radius_mm" in changes:
        if g.get("kind") not in ("cylinder", "arc_support"):
            raise GeometryError("半径編集は円柱/円弧支持に対応します。")
        g["radius_mm"] = _positive(changes["radius_mm"], "半径")
    if "thickness_mm" in changes:
        _set_yoke_thickness(g, _positive(changes["thickness_mm"], "ヨーク厚"))
    if "width_mm" in changes or "height_mm" in changes:
        _set_rectangle_size(body, _positive(changes["width_mm"], "幅") if "width_mm" in changes else None,
                            _positive(changes["height_mm"], "高さ") if "height_mm" in changes else None)
    if "Br_T" in changes:
        mag["Br_T"] = _vector(changes["Br_T"], 3, "Br")
        _detach_groups(project, [body["id"]])
    if "material_id" in changes:
        material_id = str(changes["material_id"])
        selected_material = next((m for m in project.get("materials", []) if m["id"] == material_id), None)
        if selected_material is None or selected_material.get("kind") not in (None, body.get("role")):
            raise GeometryError("部品種類に対応する登録済みの材料を選んでください。")
        mag["material_id"] = material_id
        body["material_id"] = material_id
        if selected_material.get("mu_r") is not None and "mu_r" not in changes:
            mag["mu_r"] = _positive(selected_material["mu_r"], "比透磁率")
    if "mu_r" in changes:
        mag["mu_r"] = _positive(changes["mu_r"], "比透磁率")
    geometry_bounds(g)


def edit_project(project, command, *, trusted_source=None):
    """Return a detached, revisioned design; reject invalid edits atomically.

    ``guard: true`` additionally requires all current-configuration CAD checks
    to pass.  Imports and prior results are never mutated.  Independent body
    angle edits explicitly remove that body's shared-variable association.
    """
    p = copy.deepcopy(project)
    op = command.get("type", command.get("op"))
    if p.get("array_recipe"):
        if op not in ("set_roi", "set_constraints", "set_objective"):
            raise GeometryError("磁石配置・角度は「配列条件」で変更してください。個別編集で対称・共有関係は解除できません。")
        changes = command.get("changes", {})
        if op == "set_constraints" and "minimum_gap_mm" in changes:
            if changes["minimum_gap_mm"] != p["array_recipe"]["clearance"]["minimum_mm"]:
                raise GeometryError("最低非接触隙間は「配列条件」の隙間設定から変更してください。")
    if op == "set_body":
        _set_body(p, command)
    elif op == "set_group_angle":
        group_id = str(command["group_id"])
        var = next((v for v in p.get("design_variables", []) if str(v["id"]) == group_id), None)
        if var is None:
            raise GeometryError("共有変数が見つかりません。")
        target = _finite(command["angle_deg"], "共有角度")
        if target < var.get("min_deg", -math.inf)-1e-9 or target > var.get("max_deg", math.inf)+1e-9:
            raise GeometryError("共有角度が設定された上下限の範囲外です。")
        selected = _selected(p, {"ids": var["body_ids"]})
        delta = target-float(var.get("value_deg", 0))
        for body in selected:
            if not _rotate_supported_body(p, body, target):
                _rotate_body(body, delta*float(body.get("rotation_sign", 1)))
        var["value_deg"] = target
    elif op in ("translate", "rotate", "duplicate", "delete", "array", "align", "split"):
        selected = _selected(p, command, allow_fixed=op in ("duplicate",))
        if op == "translate":
            delta = _vector(command["delta_mm"], 3, "移動量")
            transforms = {b["id"]: delta for b in selected}
            if command.get("linked"):
                if len(selected) != 1:
                    raise GeometryError("連動移動では基準部品を1つ選んでください。")
                ref = selected[0]
                if ref.get("group_id") is not None:
                    center = body_center(ref)
                    for b in p["bodies"]:
                        if b.get("group_id") == ref["group_id"]:
                            if b.get("fixed"):
                                raise GeometryError("連動グループに固定部品があります。")
                            bc = body_center(b)
                            transforms[b["id"]] = [delta[i]*(-1 if i in (0, 1) and center[i]*bc[i] < -1e-10 else 1) for i in range(3)]
            for body in p["bodies"]:
                if body["id"] in transforms:
                    _translate_geometry(body["geometry"], transforms[body["id"]])
        elif op == "rotate":
            for body in selected:
                if not _rotate_supported_body(p, body, math.degrees(body.get("angle_rad", 0))+command["angle_deg"]):
                    _rotate_body(body, command["angle_deg"], command.get("mode"))
            _detach_groups(p, [b["id"] for b in selected])
        elif op == "split":
            count = _integer(command.get("count", 2), "分割数")
            gap = _finite(command.get("gap_mm", .5), "分割間隙")
            if count < 2 or count > 100 or gap < 0 or len(p["bodies"])+(count-1)*len(selected) > 1000:
                raise GeometryError("分割数は2〜100、間隙は0以上、総部品数は1000以下です。")
            if command.get("keep_total", True) is not True:
                raise GeometryError("この版の分割は全奥行を保持します。")
            for body in selected:
                g = body["geometry"]
                if g.get("kind") not in ("prism", "cylinder") or body.get("role") != "magnet" or _contact_yoke(p, body):
                    raise GeometryError("分割は支持面接触のない内側角柱/円柱磁石に対応しています。")
                lo, hi = g["y_interval_mm"]
                length = (hi-lo-(count-1)*gap)/count
                if length <= 1e-5:
                    raise GeometryError("指定した間隙を確保すると分割磁石の長さがなくなります。")
                var = next((v for v in p.get("design_variables", []) if v["id"] == body.get("group_id")), None)
                if var is None:
                    gid = "split_"+body["id"]
                    body["group_id"] = gid
                    var = dict(id=gid, name=body["name"]+" 分割共有角", value_deg=math.degrees(body.get("angle_rad", 0))/body.get("rotation_sign", 1),
                               min_deg=-180., max_deg=180., body_ids=[body["id"]], fixed=False, kind="angle", optimization_enabled=False,
                               capability="editing_only_stage_2")
                    p.setdefault("design_variables", []).append(var)
                original = copy.deepcopy(body)
                g["y_interval_mm"] = [lo, lo+length]
                for i in range(1, count):
                    new = copy.deepcopy(original)
                    new["id"] = _next_id(p, body["id"])
                    new["name"] = new["id"]
                    new["geometry"]["name"] = new["id"]
                    start = lo+i*(length+gap)
                    new["geometry"]["y_interval_mm"] = [start, start+length]
                    p["bodies"].append(new)
                    var["body_ids"].append(new["id"])
        elif op == "delete":
            ids = {b["id"] for b in selected}
            _detach_groups(p, ids)
            p["bodies"] = [b for b in p["bodies"] if b["id"] not in ids]
            p["contacts"] = [c for c in p.get("contacts", []) if c["a"] not in ids and c["b"] not in ids]
            if not p["bodies"]:
                raise GeometryError("最後の部品は削除できません。")
        elif op in ("duplicate", "array"):
            count = 2 if op == "duplicate" else _integer(command.get("count", 2), "配列数")
            if count < 2 or count > 100 or len(p["bodies"])+(count-1)*len(selected) > 1000:
                raise GeometryError("配列数は2〜100、総部品数は1000以下にしてください。")
            if op == "duplicate":
                delta = _vector(command.get("delta_mm", [0, 10, 0]), 3, "複製移動量")
            else:
                axis = {"x": 0, "y": 1, "z": 2}.get(command.get("axis"))
                if axis is None:
                    raise GeometryError("配列方向は x/y/z から選択してください。")
                delta = [0., 0., 0.]
                delta[axis] = _finite(command["pitch_mm"], "ピッチ")
                if abs(delta[axis]) < 1e-10:
                    raise GeometryError("ピッチを0にすることはできません。")
            for i in range(1, count):
                for body in selected:
                    new = copy.deepcopy(body)
                    new["id"] = _next_id(p, body["id"])
                    new["name"] = new["id"]
                    new["fixed"] = False
                    new["group_id"] = None
                    new["geometry"]["name"] = new["id"]
                    _translate_geometry(new["geometry"], [d*i for d in delta])
                    p["bodies"].append(new)
        elif op == "align":
            axis = {"x": 0, "y": 1, "z": 2}.get(command.get("axis"))
            if axis is None:
                raise GeometryError("整列方向は x/y/z から選択してください。")
            mode = command.get("mode", "center")
            def coordinate(body):
                b = body_bounds(body)
                if mode == "center":
                    return (b[0][axis]+b[1][axis])/2
                if mode in ("min", "max"):
                    return b[0 if mode == "min" else 1][axis]
                raise GeometryError("整列方法は center/min/max です。")
            target = _finite(command.get("value_mm", sum(coordinate(b) for b in selected)/len(selected)), "整列位置")
            for b in selected:
                delta = [0., 0., 0.]
                delta[axis] = target-coordinate(b)
                _translate_geometry(b["geometry"], delta)
    elif op == "add":
        kind = command.get("kind", "prism")
        center = _vector(command.get("center_mm", [0, 0, 20]), 3, "中心")
        dimensions = _vector(command.get("dimensions_mm", [5, 10, 5]), 3, "寸法")
        if any(d <= 0 for d in dimensions):
            raise GeometryError("寸法は正にしてください。")
        name = _next_id(p, "magnet")
        g = dict(name=name, kind=kind, y_interval_mm=[center[1]-dimensions[1]/2, center[1]+dimensions[1]/2])
        if kind == "cylinder":
            g.update(radius_mm=dimensions[0]/2, center_xz_mm=[center[0], center[2]])
        elif kind == "prism":
            g["vertices_mm"] = [[center[0]+x*dimensions[0]/2, center[2]+z*dimensions[2]/2] for x, z in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]
        else:
            raise GeometryError("追加できる部品は角柱または円柱です。")
        magnet_materials = [m for m in p.get("materials", []) if m.get("kind") == "magnet"]
        material = command.get("material_id", magnet_materials[0]["id"] if magnet_materials else None)
        if material is None or not any(m["id"] == material and m.get("kind") == "magnet" for m in p.get("materials", [])):
            raise GeometryError("登録された永久磁石材料を選択してください。")
        p["bodies"].append(dict(id=name, name=name, role="magnet", geometry=g, fixed=False,
                                group_id=None, rotation_sign=1, angle_rad=0., shape_angle_rad=0., visible=True, material_id=material,
                                magnetization=dict(Br_T=_vector(command.get("Br_T", [1.2, 0, 0]), 3, "Br"),
                                                   material_id=material, mu_r=1.05, mode="coupled")))
    elif op == "set_roi":
        changes = command.get("changes", {})
        roi = p.setdefault("roi", {})
        if set(changes)-{"center_mm", "full_dimensions_mm", "shape"}:
            raise GeometryError("未対応のROI編集項目です。")
        if "shape" in changes and changes["shape"] not in ("ellipse", "ellipsoid"):
            raise GeometryError("ROIは ellipse または ellipsoid を選択してください。")
        roi.update(copy.deepcopy(changes))
        _vector(roi.get("center_mm"), 3, "ROI中心")
        d = _vector(roi.get("full_dimensions_mm"), 3, "ROI全寸法")
        if d[0] <= 0 or d[2] <= 0 or (roi.get("shape") == "ellipsoid" and d[1] <= 0):
            raise GeometryError("ROI全寸法が不正です。")
        if roi.get("shape") == "ellipse":
            roi["full_dimensions_mm"][1] = 0.
    elif op == "set_constraints":
        changes = command.get("changes", {})
        if set(changes)-{"minimum_gap_mm", "minimum_yoke_mm", "mean_floor_T"}:
            raise GeometryError("未対応の制約です。")
        for key, value in changes.items():
            v = _finite(value, key)
            if v < 0:
                raise GeometryError("制約値は0以上にしてください。")
            p.setdefault("constraints", {})[key] = v
            alias = {"minimum_gap_mm": "noncontact_gap_min_mm", "minimum_yoke_mm": "yoke_remaining_thickness_min_mm"}.get(key)
            if alias in p["constraints"]:
                p["constraints"][alias] = v
            if key == "mean_floor_T" and "mean_floor_T" in p.get("objective", {}):
                p["objective"]["mean_floor_T"] = v
    elif op == "set_objective":
        changes = command.get("changes", {})
        objective = p.get("objective", {})
        allowed = {"gradient_weight", "gradient_reference_T_m", "slope_weight"}
        if not changes or set(changes)-allowed or any(k not in objective for k in changes):
            raise GeometryError("既存の目的式に含まれる重み/勾配基準だけを変更できます。式の切替は未対応です。")
        for key, value in changes.items():
            v = _finite(value, key)
            if v < 0 or (key == "gradient_reference_T_m" and v == 0):
                raise GeometryError("目的の重みは0以上、勾配基準は0より大きくしてください。")
            objective[key] = v
    else:
        raise GeometryError(f"未対応の操作: {op}")

    for body in p["bodies"]:
        geometry_bounds(body["geometry"])
    p["revision"] = int(project.get("revision", 0))+1
    p["validation"] = {"status": "unverified_edit", "reason": "条件が変更されました。過去の数値/幾何検証はこの版に自動継承しません。"}
    metadata = p.setdefault("metadata", {})
    metadata["edited"] = True
    metadata["last_edit"] = {"type": op, "previous_revision": project.get("revision", 0)}
    metadata["results_match_current_design"] = False
    metadata.pop("all_angle_certificate", None)
    if command.get("guard"):
        check = check_geometry(p, trusted_source=trusted_source)
        if check["status"] != "passed":
            messages = [i["message"] for i in check["issues"]+check["warnings"]]
            raise GeometryError("干渉防止により変更を取り消しました: "+" / ".join(messages[:3]))
        p["validation"]["geometry"] = check
    return p
