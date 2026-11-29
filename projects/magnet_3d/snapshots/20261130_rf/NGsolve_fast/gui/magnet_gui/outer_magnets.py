"""Symmetric outer sizing and supported rotation; no CAD or field solve.

New recipes anchor the inner bottom Y edge to the yoke's central top boundary.
Legacy dimension-only recipes retain their bottom-centre contract. Explicit
support edges disambiguate generated rectangles at and above 45 degrees.
Rigid angle edits rotate Br with the magnet while preserving its magnitude.
Candidates still require the existing CAD contact/clearance/domain checks.
"""
from __future__ import annotations

import copy
import hashlib
import math
import re

SCHEMA_VERSION = "outer-size/1.0"
SYMMETRY_TOLERANCE_MM = 1e-7
_OUTER_ID = re.compile(r"^outer(?:_[LR](?:_\d+)?)?$|^mag_(?:left|right)$")
_DIMENSIONS = ("width_mm", "height_mm", "depth_mm")
_YOKE_DEFAULTS = dict(mode="fixed", support_margin_mm=0., depth_margin_mm=0., extra_thickness_mm=0.)


class OuterMagnetError(ValueError):
    pass


def normalize_yoke_settings(settings=None):
    if settings is None:
        return copy.deepcopy(_YOKE_DEFAULTS)
    required_keys = set(_YOKE_DEFAULTS)
    optional_keys = {"profile", "thickness_mode", "thickness_mm"}
    if (not isinstance(settings, dict) or not required_keys <= set(settings)
            or not set(settings) <= required_keys | optional_keys):
        raise OuterMagnetError("ヨーク追従設定の項目が不正です。")
    if settings["mode"] not in ("fixed", "follow"):
        raise OuterMagnetError("ヨークは固定または外側磁石への追従を選択してください。")
    result = {"mode": settings["mode"]}
    if "profile" in settings:
        if settings["profile"] not in ("straight", "circular"):
            raise OuterMagnetError("ヨーク外周は直線または回転軸中心の円弧を選択してください。")
        result["profile"] = settings["profile"]
    for key in ("support_margin_mm", "depth_margin_mm", "extra_thickness_mm"):
        value = _finite(settings[key], key)
        if value < 0:
            raise OuterMagnetError("ヨークの余裕寸法は0以上にしてください。")
        result[key] = value
    if result.get("profile") == "circular" and result["support_margin_mm"] != 0:
        raise OuterMagnetError("円弧外周の半径を磁石幅に一致させるには、支持面の余裕を0にしてください。")
    if "thickness_mode" in settings:
        mode = settings["thickness_mode"]
        if mode not in ("auto", "specified"):
            raise OuterMagnetError("ヨーク厚みは自動または直接指定を選択してください。")
        result["thickness_mode"] = mode
        if mode == "specified":
            if settings["mode"] != "follow":
                raise OuterMagnetError("ヨーク厚みを直接指定する場合は、ヨークの追従を有効にしてください。")
            if "thickness_mm" not in settings:
                raise OuterMagnetError("直接指定するヨーク厚みが必要です。")
    elif "thickness_mm" in settings:
        raise OuterMagnetError("ヨーク厚みの値にはthickness_modeの指定が必要です。")
    if "thickness_mm" in settings:
        result["thickness_mm"] = _positive(settings["thickness_mm"], "ヨーク厚み")
    return result


def _finite(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise OuterMagnetError(f"{label}: 有限の数値を入力してください。")
    return float(value)


def _positive(value, label):
    value = _finite(value, label)
    if value <= 0:
        raise OuterMagnetError(f"{label}: 0より大きい値が必要です。")
    return value


def _vector(value, length, label):
    if not isinstance(value, (list, tuple)) or len(value) != length:
        raise OuterMagnetError(f"{label}: {length}成分が必要です。")
    return [_finite(v, label) for v in value]


def _frame(body):
    g = body.get("geometry", {})
    vertices = g.get("vertices_mm")
    if g.get("kind") != "prism" or not isinstance(vertices, (list, tuple)) or len(vertices) != 4:
        raise OuterMagnetError(f"{body.get('id', '')}: 外側寸法編集は4頂点の矩形角柱に対応しています。")
    p = [_vector(v, 2, "外側磁石の頂点") for v in vertices]
    ylo, yhi = _vector(g.get("y_interval_mm"), 2, "外側磁石の奥行区間")
    if yhi <= ylo:
        raise OuterMagnetError("外側磁石の奥行区間が退化しています。")
    edges = [[p[(i+1) % 4][k]-p[i][k] for k in (0, 1)] for i in range(4)]
    lengths = [math.hypot(*e) for e in edges]
    if not all(math.isfinite(n) and n > 1e-10 for n in lengths):
        raise OuterMagnetError("外側磁石の辺が退化しています。")
    units = [[e[k]/lengths[i] for k in (0, 1)] for i, e in enumerate(edges)]
    if any(abs(sum(units[i][k]*units[(i+1) % 4][k] for k in (0, 1))) > 1e-9 for i in range(4)):
        raise OuterMagnetError("矩形ではない外側磁石の寸法編集には対応していません。")
    if any(math.hypot(*(edges[i][k]+edges[i+2][k] for k in (0, 1))) > max(lengths)*1e-9 for i in (0, 1)):
        raise OuterMagnetError("外側磁石の対辺が一致していません。")
    explicit = g.get("support_edge_indices")
    if explicit is not None:
        if (not isinstance(explicit, list) or len(explicit) != 2
                or any(isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < 4 for i in explicit)
                or explicit[1] != (explicit[0]+1) % 4):
            raise OuterMagnetError("外側磁石の支持辺の指定が不正です。")
        bottom = explicit[0]
    else:
        horizontal = [abs(unit[0]) for unit in units]
        if abs(horizontal[0]-horizontal[1]) < 1e-8:
            raise OuterMagnetError("45度付近の矩形は支持辺の向きを一意に判別できません。")
        pair = (0, 2) if horizontal[0] > horizontal[1] else (1, 3)
        bottom = min(pair, key=lambda i: (p[i][1]+p[(i+1) % 4][1])/2)
    a, b = p[bottom], p[(bottom+1) % 4]
    if a[0] > b[0]:
        a, b = b, a
    width = math.dist(a, b)
    u = [(b[k]-a[k])/width for k in (0, 1)]
    v = [-u[1], u[0]]
    anchor = [(a[k]+b[k])/2 for k in (0, 1)]
    center = [sum(vertex[k] for vertex in p)/4 for k in (0, 1)]
    height = 2*sum((center[k]-anchor[k])*v[k] for k in (0, 1))
    if height <= 1e-10 or not math.isfinite(height):
        raise OuterMagnetError("外側磁石の高さが退化しています。")
    return dict(points=p, bottom_indices={bottom, (bottom+1) % 4}, bottom=[a, b],
                width_mm=width, height_mm=height, depth_mm=yhi-ylo,
                u=u, v=v, anchor_xz=anchor, y_interval=[ylo, yhi],
                center=center, y_center=(ylo+yhi)/2, tilt_deg=math.degrees(math.atan2(u[1], u[0])))


def bottom_edge_vertices(body):
    """Return the supported rectangle edge independent of its aspect ratio."""
    return copy.deepcopy(_frame(body)["bottom"])


def support_is_subset(body, original, tolerance=SYMMETRY_TOLERANCE_MM):
    """Whether the current bottom extrusion is contained in the original face.

    This does not establish contact by itself. It permits a caller to retain a
    trusted conservative thickness bound only when the whole yoke is unchanged.
    """
    try:
        tolerance = _finite(tolerance, "支持面の包含許容差")
        if tolerance < 0:
            return False
        new, old = _frame(body), _frame(original)
        a, b = old["bottom"]
        length = math.dist(a, b)
        for point in new["bottom"]:
            delta = [point[k]-a[k] for k in (0, 1)]
            along = sum(delta[k]*old["u"][k] for k in (0, 1))
            normal = sum(delta[k]*old["v"][k] for k in (0, 1))
            if abs(normal) > tolerance or not -tolerance <= along <= length+tolerance:
                return False
        return (new["y_interval"][0] >= old["y_interval"][0]-tolerance
                and new["y_interval"][1] <= old["y_interval"][1]+tolerance)
    except (OuterMagnetError, TypeError, KeyError, AttributeError, OverflowError):
        return False


def _matches(a, b, sx=1, sy=1):
    ai, bi = a["y_interval"], b["y_interval"]
    expected = ai if sy == 1 else [-ai[1], -ai[0]]
    if any(abs(x-y) > SYMMETRY_TOLERANCE_MM for x, y in zip(expected, bi)):
        return False
    remaining = list(b["points"])
    for x, z in a["points"]:
        found = next((i for i, p in enumerate(remaining) if math.dist([sx*x, z], p) <= SYMMETRY_TOLERANCE_MM), None)
        if found is None:
            return False
        remaining.pop(found)
    return True


def _canonical(project):
    bodies = project.get("bodies")
    if not isinstance(bodies, list) or any(not isinstance(b, dict) for b in bodies):
        raise OuterMagnetError("部品一覧が不正です。")
    by_id = {b.get("id"): b for b in bodies}
    if len(by_id) != len(bodies) or any(not isinstance(k, str) for k in by_id):
        raise OuterMagnetError("部品IDが不正または重複しています。")
    yokes = {bid for bid, body in by_id.items() if body.get("role") == "yoke"}
    contacts = project.get("contacts", [])
    outer = []
    recipe = project.get("array_recipe") or {}
    managed = set(recipe.get("managed_body_ids", [])) | set(recipe.get("body_bindings", {}).values())
    for body in bodies:
        if body.get("role") != "magnet":
            continue
        source = body.get("source_magnet") or {}
        if not isinstance(source, dict):
            raise OuterMagnetError("磁石の出典が不正です。")
        named = bool(_OUTER_ID.fullmatch(body["id"]))
        if not named and "outer_variable" not in source:
            continue
        if "inner_variable" in source or body["id"] in managed or body.get("array_recipe_id"):
            raise OuterMagnetError("内側配列に属する部品を外側寸法編集の対象にはできません。")
        supports = []
        for c in contacts:
            if not isinstance(c, dict):
                raise OuterMagnetError("接触条件が不正です。")
            other = c.get("b") if c.get("a") == body["id"] else c.get("a") if c.get("b") == body["id"] else None
            if other in yokes and c.get("kind", c.get("type")) == "contact" and c.get("full_support", True) is not False:
                supports.append(other)
        if len(supports) != 1:
            raise OuterMagnetError(f"{body['id']}: 支持ヨークとの底面接触条件を一意に確認できません。")
        frame = _frame(body)
        if abs(frame["anchor_xz"][0]) <= SYMMETRY_TOLERANCE_MM:
            raise OuterMagnetError("左右の外側磁石を区別できません。")
        outer.append((body, frame, supports[0]))
    if not outer:
        raise OuterMagnetError("対応する外側矩形磁石とヨーク接触条件が見つかりません。")
    frames = {b["id"]: f for b, f, _ in outer}
    support_ids = {b["id"]: y for b, _, y in outer}
    groups, visited = [], set()
    for bid in sorted(frames, key=lambda k: (abs(frames[k]["y_center"]), k)):
        if bid in visited:
            continue
        ids = set()
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            matches = [other for other, frame in frames.items() if _matches(frames[bid], frame, sx, sy)]
            if len(matches) != 1:
                raise OuterMagnetError(f"{bid}: X左右・Y前後の形状対称を一意に確認できません。")
            ids.add(matches[0])
        if len(ids) not in (2, 4) or ids & visited:
            raise OuterMagnetError("外側磁石の対称グループが重複しています。")
        if len({support_ids[i] for i in ids}) != 1:
            raise OuterMagnetError("対称な外側磁石の支持ヨークが共通ではありません。")
        representative = min((i for i in ids if frames[i]["anchor_xz"][0] > 0), key=lambda i: (abs(frames[i]["y_center"]), -frames[i]["y_center"], i))
        frame = frames[representative]
        if any(abs(frames[i][key]-frame[key]) > SYMMETRY_TOLERANCE_MM for i in ids for key in _DIMENSIONS):
            raise OuterMagnetError("対称グループ内で外側磁石の寸法が異なります。")
        group_id = "outer_"+hashlib.sha256("\0".join(sorted(ids)).encode()).hexdigest()[:12]
        groups.append(dict(id=group_id, body_ids=sorted(ids), representative=representative,
                           frame=frame, support_id=support_ids[bid]))
        visited.update(ids)
    return groups, frames


def normalize_outer_angle(angle):
    keys = {"mode", "initial_deg", "min_deg", "max_deg"}
    if not isinstance(angle, dict) or set(angle) != keys or angle["mode"] not in ("fixed", "optimize"):
        raise OuterMagnetError("外側角度は初期角・固定/最適化・上下限を指定してください。")
    result = {"mode": angle["mode"]}
    for key in ("initial_deg", "min_deg", "max_deg"):
        result[key] = _finite(angle[key], key)
        if not -90 < result[key] < 90:
            raise OuterMagnetError("外側支持角は−90度より大きく90度未満で指定してください（負：内向き、正：外向き）。")
    if result["min_deg"] > result["max_deg"]:
        raise OuterMagnetError("外側角度の下限が上限を超えています。")
    if result["mode"] == "optimize" and not (result["min_deg"] < result["max_deg"] and
            result["min_deg"] <= result["initial_deg"] <= result["max_deg"]):
        raise OuterMagnetError("最適化の初期角は下限以上・上限以下、下限は上限未満にしてください。")
    return result


def _support_angle(frame):
    # The support owns the left/right side even if an inward-tilted tall
    # magnet crosses X=0. Such candidates still go through collision checks.
    side = 1 if frame["anchor_xz"][0] > 0 else -1
    angle = -side*frame["tilt_deg"]
    return angle


def _angle_for_group(project, group):
    saved = project.get("outer_layout", {})
    matches = [g for g in saved.get("groups", []) if g.get("id") == group["id"]]
    if matches:
        angle = normalize_outer_angle(matches[0]["angle"])
        if abs(angle["initial_deg"]-_support_angle(group["frame"])) > 1e-7:
            raise OuterMagnetError("外側角度の設定と現在の形状が一致しません。")
        return angle
    value = _support_angle(group["frame"])
    if not -90 < value < 90:
        raise OuterMagnetError("支持角が−90度より大きく90度未満の外側磁石に対応しています。")
    # Import useful source bounds without enabling an optimization implicitly.
    variables = [v for v in project.get("design_variables", [])
                 if set(v.get("body_ids", [])) == set(group["body_ids"])]
    lo, hi = min(0., value), max(30., value)
    if len(variables) == 1:
        source = variables[0]
        if -90 < source.get("min_deg", -90) <= value <= source.get("max_deg", 90) < 90:
            lo, hi = source["min_deg"], source["max_deg"]
    return dict(mode="fixed", initial_deg=value, min_deg=lo, max_deg=hi)


def check_outer_layout(project):
    """Read-only consistency of saved motion settings and physical geometry."""
    if "outer_layout" not in project:
        return []
    try:
        layout = project["outer_layout"]
        if not isinstance(layout, dict) or set(layout) != {"anchor_mode", "groups"} or layout["anchor_mode"] != "inner_bottom_edge":
            raise OuterMagnetError("外側回転設定の基準は底面内側の辺にしてください。")
        groups, frames = _canonical(project)
        from .yoke_fit import support_pivots
        pivots = support_pivots(project)
        if (not isinstance(layout["groups"], list) or len(layout["groups"]) != len(groups)
                or any(not isinstance(g, dict) or set(g) != {"id", "angle"} for g in layout["groups"])
                or {g["id"] for g in layout["groups"]} != {g["id"] for g in groups}):
            raise OuterMagnetError("外側角度の対称グループが現在の形状と一致しません。")
        for group in groups:
            angle = _angle_for_group(project, group)
            variables = [v for v in project.get("design_variables", []) if v.get("id") == "outer_angle_"+group["id"]]
            if len(variables) != 1:
                raise OuterMagnetError("外側角度の設計変数がありません。")
            v = variables[0]
            optimized = angle["mode"] == "optimize"
            if optimized and normalize_yoke_settings(project.get("outer_yoke"))["mode"] != "follow":
                raise OuterMagnetError("外側角度を最適化する場合はヨーク追従が必要です。")
            expected_min = angle["min_deg"] if optimized else angle["initial_deg"]
            expected_max = angle["max_deg"] if optimized else angle["initial_deg"]
            if (set(v.get("body_ids", [])) != set(group["body_ids"])
                    or len(v.get("body_ids", [])) != len(group["body_ids"])
                    or v.get("value_deg") != angle["initial_deg"]
                    or v.get("min_deg") != expected_min or v.get("max_deg") != expected_max
                    or v.get("optimization_enabled") is not optimized or v.get("fixed") is not (not optimized)):
                raise OuterMagnetError("外側角度と最適化変数の設定が一致しません。")
            if v.get("kind") != "supported_rotation" or v.get("axis") != "Y" or v.get("pivot") != "inner_bottom_edge":
                raise OuterMagnetError("外側設計変数の回転軸・角度方式が一致しません。")
            for bid in group["body_ids"]:
                body = next(b for b in project["bodies"] if b["id"] == bid)
                if body.get("group_id") != v["id"] or abs(_support_angle(frames[bid])-angle["initial_deg"]) > 1e-7:
                    raise OuterMagnetError("左右・前後の角度対応が不一致です。")
                owners = [other["id"] for other in project["design_variables"] if bid in other.get("body_ids", [])]
                if owners != [v["id"]]:
                    raise OuterMagnetError("外側磁石が複数の設計変数に重複して登録されています。")
                side = 1 if frames[bid]["anchor_xz"][0] > 0 else -1
                alpha = math.radians(angle["initial_deg"])
                if (body.get("angle_convention") != "support_angle" or body.get("rotation_sign") != -side
                        or abs(_finite(body.get("angle_rad"), "支持角")-alpha) > 1e-9
                        or abs(_finite(body.get("shape_angle_rad"), "本体角")+side*alpha) > 1e-9
                        or abs(_finite(body["geometry"].get("actual_angle_rad"), "形状角")+side*alpha) > 1e-9):
                    raise OuterMagnetError("外側磁石の角度情報と実形状が一致しません。")
                inner = min(frames[bid]["bottom"], key=lambda q: abs(q[0]))
                if math.dist(inner, pivots[bid]) > SYMMETRY_TOLERANCE_MM:
                    raise OuterMagnetError("外側磁石の内側底辺とヨークの回転軸が一致しません。")
                def leaves(g):
                    if g.get("kind") == "union":
                        return [leaf for part in g["parts"] for leaf in leaves(part)]
                    return [g]
                yoke = next(b for b in project["bodies"] if b["id"] == group["support_id"])
                supports = [g for g in leaves(yoke["geometry"]) if g.get("name") in (bid+"_support", bid+"_fit_support")]
                for support in supports:
                    if support.get("kind") == "prism":
                        points = support["vertices_mm"]
                        inner_z = [q[1] for q in points if abs(q[0]-pivots[bid][0]) <= SYMMETRY_TOLERANCE_MM]
                        if (abs(min(side*q[0] for q in points)-side*pivots[bid][0]) > SYMMETRY_TOLERANCE_MM
                                or not inner_z or abs(max(inner_z)-pivots[bid][1]) > SYMMETRY_TOLERANCE_MM):
                            raise OuterMagnetError("ヨーク支持面の内側の辺と回転軸が一致しません。追従を有効にして再生成してください。")
        return []
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return [str(exc)]


def describe_outer_magnets(project):
    """Initialize a dimension-only recipe from the currently accepted geometry."""
    try:
        groups, frames = _canonical(project)
        descriptors, recipe_groups = [], []
        for group in groups:
            f = group["frame"]
            recipe_groups.append(dict(id=group["id"], **{k: f[k] for k in _DIMENSIONS}, angle=_angle_for_group(project, group)))
            centre = abs(f["y_center"]) <= SYMMETRY_TOLERANCE_MM
            name = "外側 左右ペア" if len(groups) == 1 and centre else "外側 中央左右ペア" if centre else f"外側 前後左右（|Y|={abs(f['y_center']):g} mm）"
            descriptors.append(dict(id=group["id"], name=name, body_ids=group["body_ids"],
                anchor="bottom_center", anchor_mm=[f["anchor_xz"][0], f["y_center"], f["anchor_xz"][1]],
                anchors_mm=[dict(body_id=i, point_mm=[frames[i]["anchor_xz"][0], frames[i]["y_center"], frames[i]["anchor_xz"][1]]) for i in group["body_ids"]],
                tilt_deg=f["tilt_deg"], symmetry="XY", yoke_id=group["support_id"],
                representative_body_id=group["representative"], **{k: f[k] for k in _DIMENSIONS}))
        settings = normalize_yoke_settings(project.get("outer_yoke"))
        from .yoke_fit import describe_yoke_support
        support = describe_yoke_support(project)
        if support.get("available"):
            from .yoke_fit import support_pivots
            pivots = support_pivots(project)
        else:
            pivots = {bid: min(f["bottom"], key=lambda v: abs(v[0])) for bid, f in frames.items()}
        for descriptor in descriptors:
            bid = descriptor["representative_body_id"]
            x, z = pivots[bid]
            descriptor.update(pivot_mm=[x, frames[bid]["y_center"], z], pivot_axis="Y", anchor_mode="inner_bottom_edge")
        warnings = ["幅は支持面に沿う長さ、高さは支持面から上向きの長さ、奥行は各Y区間の長さです。",
                    "内側底辺の稜線と奥行中心を基準に変更します。角度変更では本体と磁化Brを連動し、接触・隙間・干渉を検査します。"]
        summary = dict(groups=len(groups), outer_magnets=len(frames), new_field_solves=0)
        if support.get("summary") is not None:
            summary["yoke"] = support["summary"]
        return dict(status="available", recipe=dict(schema_version=SCHEMA_VERSION, groups=recipe_groups, yoke=settings, anchor_mode="inner_bottom_edge"),
                    yoke_support=support,
                    descriptors=descriptors, warnings=warnings,
                    summary=summary)
    except (OuterMagnetError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        return dict(status="unavailable", recipe=None, descriptors=[], summary={}, warnings=[], reason=str(exc))


def resize_outer_magnets(project, recipe):
    """Return a revisioned, unverified candidate; never mutate the input project."""
    if (not isinstance(recipe, dict) or not {"schema_version", "groups"} <= set(recipe)
            or set(recipe)-{"schema_version", "groups", "yoke", "anchor_mode"}
            or recipe.get("schema_version") != SCHEMA_VERSION):
        raise OuterMagnetError("外側寸法レシピの形式が不正です。")
    anchor_mode = recipe.get("anchor_mode", "bottom_center")
    if anchor_mode not in ("bottom_center", "inner_bottom_edge"):
        raise OuterMagnetError("外側磁石の回転基準が不正です。")
    modern = anchor_mode == "inner_bottom_edge"
    settings = normalize_yoke_settings(recipe.get("yoke"))
    groups, frames = _canonical(project)
    supplied = recipe.get("groups")
    if not isinstance(supplied, list) or len(supplied) != len(groups):
        raise OuterMagnetError("外側の対称グループをすべて指定してください。")
    requested, angles = {}, {}
    for item in supplied:
        if (not isinstance(item, dict) or set(item) != {"id", *_DIMENSIONS, *(["angle"] if modern else [])}
                or not isinstance(item.get("id"), str) or item["id"] in requested):
            raise OuterMagnetError("外側寸法グループが不正、欠落、または重複しています。")
        requested[item["id"]] = {key: _positive(item[key], key) for key in _DIMENSIONS}
        if modern:
            angles[item["id"]] = normalize_outer_angle(item["angle"])
    if set(requested) != {g["id"] for g in groups}:
        raise OuterMagnetError("現在の外側磁石とグループIDが一致しません。")
    p = copy.deepcopy(project)
    bodies = {b["id"]: b for b in p["bodies"]}
    changed = []
    pivots, envelopes = {}, {}
    if modern:
        from .yoke_fit import support_pivots
        pivots = support_pivots(project)
        if settings["mode"] == "fixed" and any(
                math.dist(min(f["bottom"], key=lambda q: abs(q[0])), pivots[bid]) > SYMMETRY_TOLERANCE_MM
                for bid, f in frames.items()):
            raise OuterMagnetError("旧配置の回転軸を内側の辺へ揃えるには、ヨーク追従を有効にしてください。")
        if any(a["mode"] == "optimize" for a in angles.values()) and settings["mode"] != "follow":
            raise OuterMagnetError("外側角度を最適化する場合は、ヨークの追従を有効にしてください。")
    for group in groups:
        target = requested[group["id"]]
        if modern:
            alpha = math.radians(angles[group["id"]]["initial_deg"])
            for bid in group["body_ids"]:
                body, f = bodies[bid], frames[bid]
                side = 1 if f["anchor_xz"][0] > 0 else -1
                pivot = pivots[bid]
                outward = [side*math.cos(alpha), -math.sin(alpha)]
                normal = [side*math.sin(alpha), math.cos(alpha)]
                # Keep the original vertex order and explicitly record the
                # supporting edge, including the otherwise ambiguous 45 deg.
                old_inner = min(f["bottom"], key=lambda q: abs(q[0]))
                old_outward = [side*x for x in f["u"]]
                vertices = []
                for index, point in enumerate(f["points"]):
                    far = sum((point[k]-old_inner[k])*old_outward[k] for k in (0, 1)) > f["width_mm"]/2
                    top = index not in f["bottom_indices"]
                    vertices.append([pivot[k]+int(far)*target["width_mm"]*outward[k]
                                     +int(top)*target["height_mm"]*normal[k] for k in (0, 1)])
                g = body["geometry"]
                old_angle = -side*math.radians(_support_angle(f))
                new_angle = -side*alpha
                delta = new_angle-old_angle
                bx, by, bz = body["magnetization"]["Br_T"]
                body["magnetization"]["Br_T"] = [bx*math.cos(delta)-bz*math.sin(delta), by,
                                                  bx*math.sin(delta)+bz*math.cos(delta)]
                body["magnetization"]["mode"] = "coupled"
                g.update(vertices_mm=vertices,
                         y_interval_mm=[f["y_center"]-target["depth_mm"]/2, f["y_center"]+target["depth_mm"]/2],
                         support_edge_indices=[i for i in range(4) if {i, (i+1) % 4} == f["bottom_indices"]])
                edge = g["support_edge_indices"][0]
                g["support_edge_indices"] = [edge, (edge+1) % 4]
                for key, value in target.items():
                    if key in g:
                        g[key] = value
                if "center_xz_mm" in g:
                    g["center_xz_mm"] = [sum(v[k] for v in vertices)/4 for k in (0, 1)]
                g["actual_angle_rad"] = new_angle
                body.update(shape_angle_rad=new_angle, angle_rad=alpha, angle_convention="support_angle",
                            rotation_sign=-side, group_id="outer_angle_"+group["id"])
                _frame(body)
                if body != next(b for b in project["bodies"] if b["id"] == bid):
                    changed.append(bid)
                if angles[group["id"]]["mode"] == "optimize":
                    envelopes[bid] = [angles[group["id"]]["min_deg"], angles[group["id"]]["max_deg"]]
            continue
        changes = {key for key in _DIMENSIONS if target[key] != group["frame"][key]}
        if not changes:
            continue
        for bid in group["body_ids"]:
            body, f = bodies[bid], frames[bid]
            g = body["geometry"]
            dw = target["width_mm"]-f["width_mm"] if "width_mm" in changes else 0.
            dh = target["height_mm"]-f["height_mm"] if "height_mm" in changes else 0.
            if dw or dh:
                vertices = []
                for index, point in enumerate(f["points"]):
                    side = 1 if sum((point[k]-f["anchor_xz"][k])*f["u"][k] for k in (0, 1)) > 0 else -1
                    top = 0 if index in f["bottom_indices"] else 1
                    vertices.append([point[k]+side*dw*f["u"][k]/2+top*dh*f["v"][k] for k in (0, 1)])
                g["vertices_mm"] = vertices
                if "center_xz_mm" in g:
                    g["center_xz_mm"] = [sum(v[k] for v in vertices)/4 for k in (0, 1)]
            if "depth_mm" in changes:
                depth = target["depth_mm"]
                g["y_interval_mm"] = [f["y_center"]-depth/2, f["y_center"]+depth/2]
            for key in changes:
                if key in g:
                    g[key] = target[key]
            _frame(body)  # Reject nonrepresentable numerical degeneracy, not collisions.
            changed.append(bid)
    # Symmetry must still hold after all groups were changed, including the
    # meaningful case of a centre pair plus a distinct front/back quartet.
    yoke_summary = None
    if settings["mode"] == "follow":
        from .yoke_fit import fit_yoke
        fitted = fit_yoke(project, p, settings, pivot_mode="inner_bottom" if modern else "center",
                          angle_envelopes=envelopes)
        p, yoke_summary = fitted["project"], fitted["summary"]
        changed.extend(b["id"] for b in p["bodies"]
                       if b["role"] == "yoke" and b != bodies[b["id"]])
    p["outer_yoke"] = settings
    if modern:
        p["outer_layout"] = dict(anchor_mode=anchor_mode, groups=[dict(id=g["id"], angle=angles[g["id"]]) for g in groups])
        # Retain every unrelated inner variable and its existing constraints.
        variables = []
        for variable in p.get("design_variables", []):
            if not set(variable.get("body_ids", [])) & set(frames):
                variables.append(variable)
            else:
                variable["body_ids"] = [bid for bid in variable["body_ids"] if bid not in frames]
                if variable["body_ids"]:
                    variables.append(variable)
        for group in groups:
            angle = angles[group["id"]]
            optimized = angle["mode"] == "optimize"
            variables.append(dict(id="outer_angle_"+group["id"], name="外側支持角", kind="supported_rotation",
                value_deg=angle["initial_deg"], min_deg=angle["min_deg"] if optimized else angle["initial_deg"],
                max_deg=angle["max_deg"] if optimized else angle["initial_deg"], body_ids=group["body_ids"],
                fixed=not optimized, optimization_enabled=optimized, capability="configuration_only_stage_2",
                pivot="inner_bottom_edge", axis="Y"))
        p["design_variables"] = variables
    descriptor = describe_outer_magnets(p)
    if descriptor["status"] != "available":
        raise OuterMagnetError(descriptor["reason"])
    if yoke_summary is None:
        yoke_summary = descriptor["summary"].get("yoke")
    revision = project.get("revision", 0)
    if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
        raise OuterMagnetError("プロジェクトの版番号が不正です。")
    p["revision"] = revision+1
    p["validation"] = dict(status="unverified_outer_edit", reason="外側磁石の寸法候補です。支持面・干渉・隙間・計算領域の検査が必要です。")
    p.setdefault("metadata", {}).update(edited=True, results_match_current_design=False,
        last_edit=dict(type="outer_size", previous_revision=revision, body_ids=changed))
    p["metadata"].pop("all_angle_certificate", None)
    summary = dict(
        groups=len(groups), outer_magnets=len(frames), changed_body_ids=changed,
        warnings=descriptor["warnings"], new_field_solves=0)
    if yoke_summary is not None:
        summary["yoke"] = yoke_summary
        summary["warnings"] = list(dict.fromkeys(summary["warnings"] + yoke_summary.get("warnings", [])))
    if envelopes:
        summary["warnings"].append("外側角度の最適化範囲を保存します。干渉検査は初期角に対するもので、範囲全体の非干渉は未確認です。")
    summary["outer_rotation"] = dict(status="range_not_verified" if envelopes else "fixed_initial_angle",
        optimized_groups=[gid for gid, angle in angles.items() if angle["mode"] == "optimize"],
        solver_executed=False)
    return dict(project=p, recipe=descriptor["recipe"], summary=summary)
