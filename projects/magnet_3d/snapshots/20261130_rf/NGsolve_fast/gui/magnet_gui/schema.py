"""Versioned, solver-independent GUI project data.

Validation is deliberately read-only.  It never imports a case's Python code or
repairs values silently; geometry/physics checks live in their respective layers.
"""
from __future__ import annotations

import hashlib
import json
import math

SCHEMA_VERSION = "1.0"
UNITS = {"length": "mm", "angle": "deg", "field": "T"}


def project_digest(project: dict) -> str:
    """Content identity, including preserved provenance and exact numeric values."""
    return hashlib.sha256(json.dumps(project, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode("utf8")).hexdigest()


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _vector(value, n):
    return isinstance(value, list) and len(value) == n and all(_finite(x) for x in value)


def validate_project(project: dict) -> list[str]:
    errors = []
    if not isinstance(project, dict):
        return ["設定はJSONオブジェクトである必要があります。"]
    if project.get("schema_version") != SCHEMA_VERSION:
        errors.append("未対応の設定スキーマです。対応版は 1.0 です。")
    if project.get("units") != UNITS:
        errors.append("保存単位は長さ mm・角度 deg・磁束密度 T である必要があります。")
    if not isinstance(project.get("name"), str) or not project["name"].strip():
        errors.append("プロジェクト名を入力してください。")
    rev = project.get("revision")
    if not isinstance(rev, int) or isinstance(rev, bool) or rev < 0:
        errors.append("リビジョンは0以上の整数である必要があります。")
    try:
        json.dumps(project, allow_nan=False)
    except (ValueError, TypeError):
        errors.append("設定に非有限数値またはJSONに保存できない値があります。")

    def geometry(g, label, level=0):
        if not isinstance(g, dict) or level > 16:
            errors.append(f"{label}: 形状定義が不正です。")
            return
        kind = g.get("kind")
        if kind == "union":
            parts = g.get("parts")
            if not isinstance(parts, list) or not parts:
                errors.append(f"{label}: ヨークの構成部品がありません。")
                return
            for i, p in enumerate(parts):
                geometry(p, f"{label}/{i+1}", level + 1)
            return
        ys = g.get("y_interval_mm")
        if not _vector(ys, 2) or ys[1] <= ys[0]:
            errors.append(f"{label}: 奥行区間は有限数の開始 < 終了にしてください。")
        if kind == "prism":
            p = g.get("vertices_mm")
            if not isinstance(p, list) or len(p) < 3 or not all(_vector(x, 2) for x in p):
                errors.append(f"{label}: 断面には3点以上の有限なXZ座標が必要です。")
            else:
                area = abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(p, p[1:]+p[:1]))) / 2
                if area < 1e-10:
                    errors.append(f"{label}: 断面積がゼロです。")
        elif kind == "cylinder":
            if not _vector(g.get("center_xz_mm"), 2) or not _finite(g.get("radius_mm")) or g["radius_mm"] <= 0:
                errors.append(f"{label}: 円柱中心と正の半径を設定してください。")
        elif kind == "arc_support":
            required = ("radius_mm", "thickness_mm", "alpha_rad", "pivot_x_mm", "side")
            if not all(_finite(g.get(k)) for k in required):
                errors.append(f"{label}: 円弧ヨークのパラメータが不正です。")
            elif not (g["thickness_mm"] > 0 and g["radius_mm"] > 0 and g["side"] in (-1, 1)):
                errors.append(f"{label}: 円弧の厚さ・半径・左右符号を確認してください。")
            elif not -math.pi/2 < g["alpha_rad"] < math.asin(min(1., g["thickness_mm"]/g["radius_mm"])):
                errors.append(f"{label}: 円弧支持角が有効な範囲外です。")
        else:
            errors.append(f"{label}: 未対応の形状種類 {kind!r} です。")

    bodies = project.get("bodies")
    if not isinstance(bodies, list) or not bodies:
        errors.append("少なくとも1個の部品が必要です。")
        bodies = []
    if len(bodies) > 2000:
        errors.append("この版は2000部品までの編集に対応しています。")
    ids = set()
    for i, body in enumerate(bodies):
        if not isinstance(body, dict):
            errors.append(f"部品{i+1}: オブジェクトである必要があります。")
            continue
        bid = body.get("id")
        if not isinstance(bid, str) or not bid or bid in ids:
            errors.append(f"部品{i+1}: 部品IDが空または重複しています。")
        else:
            ids.add(bid)
        label = str(body.get("name", bid))
        if body.get("role") not in ("magnet", "yoke"):
            errors.append(f"{label}: 部品の役割が不正です。")
        geometry(body.get("geometry"), label)
        if body.get("role") == "magnet":
            m = body.get("magnetization", {})
            if not isinstance(m, dict):
                errors.append(f"{label}: 磁化設定が不正です。")
                continue
            if not _vector(m.get("Br_T"), 3):
                errors.append(f"{label}: 磁化には3成分の有限数を指定してください。")
            if not _finite(m.get("mu_r")) or m["mu_r"] <= 0:
                errors.append(f"{label}: 比透磁率は正の有限数である必要があります。")
            if m.get("mode") not in ("fixed", "coupled", "magnetization"):
                errors.append(f"{label}: 回転方式が不正です。")
    roi = project.get("roi", {})
    if not isinstance(roi, dict):
        errors.append("ROI定義が不正です。")
    else:
        if roi.get("shape") not in ("ellipse", "ellipsoid"):
            errors.append("ROIは面積楕円または体積楕円体を選択してください。")
        if not _vector(roi.get("center_mm"), 3):
            errors.append("ROI中心はXYZの3成分で指定してください。")
        dims = roi.get("full_dimensions_mm")
        if not _vector(dims, 3) or dims[0] <= 0 or dims[2] <= 0 or (roi.get("shape") == "ellipsoid" and dims[1] <= 0):
            errors.append("ROIの全寸法は正の値を指定してください。")
        elif roi.get("shape") == "ellipse" and dims[1] != 0:
            errors.append("面積楕円ROIのY方向寸法は0である必要があります。")
    constraints = project.get("constraints", {})
    if not isinstance(constraints, dict):
        errors.append("制約設定が不正です。")
    else:
        for k in ("minimum_gap_mm", "minimum_yoke_mm", "mean_floor_T"):
            if not _finite(constraints.get(k)) or constraints[k] < 0:
                errors.append(f"制約 {k}: 0以上の有限数を指定してください。")
    variables = project.get("design_variables", [])
    if not isinstance(variables, list):
        errors.append("設計変数一覧が不正です。")
        variables = []
    varids = set()
    for v in variables:
        if not isinstance(v, dict):
            errors.append("設計変数の定義が不正です。")
            continue
        vid = v.get("id")
        if not isinstance(vid, str) or vid in varids:
            errors.append("設計変数IDが不正または重複しています。")
        else:
            varids.add(vid)
        if not all(_finite(v.get(k)) for k in ("value_deg", "min_deg", "max_deg")):
            errors.append(f"{vid}: 角度と上下限は有限数を指定してください。")
        elif v["min_deg"] > v["max_deg"] or not v["min_deg"]-1e-7 <= v["value_deg"] <= v["max_deg"]+1e-7:
            errors.append(f"{vid}: 角度が上下限の範囲外です。")
        if not isinstance(v.get("body_ids"), list) or any(not isinstance(b, str) or b not in ids for b in v["body_ids"]):
            errors.append(f"{vid}: 存在しない部品への参照があります。")
    contacts = project.get("contacts", [])
    if not isinstance(contacts, list):
        errors.append("接触関係は一覧で指定してください。")
        contacts = []
    for c in contacts:
        if not isinstance(c, dict) or not isinstance(c.get("a"), str) or not isinstance(c.get("b"), str) or c["a"] not in ids or c["b"] not in ids:
            errors.append("接触関係に存在しない部品への参照があります。")
    if "array_recipe" in project and not isinstance(project["array_recipe"], dict):
        errors.append("配列条件が欠落または不正です。生成部品と一緒に保存してください。")
    if "array_recipe" not in project and (
            any(isinstance(b, dict) and any(k in b for k in ("array_recipe_id", "array_site_id", "array_segment_index")) for b in bodies)
            or any(isinstance(v, dict) and "array_recipe_id" in v for v in variables)):
        errors.append("配列から生成した部品・共有角に対応する配列条件がありません。")
    if "array_recipe" in project and not errors:
        from .array_recipe import check_recipe_consistency
        errors.extend(check_recipe_consistency(project))
    if "outer_yoke" in project:
        from .outer_magnets import normalize_yoke_settings
        try:
            if project["outer_yoke"] is None:
                raise ValueError("ヨーク追従設定が欠落しています。")
            normalize_yoke_settings(project["outer_yoke"])
        except ValueError as exc:
            errors.append(str(exc))
    if "outer_layout" in project and not errors:
        from .outer_magnets import check_outer_layout
        errors.extend(check_outer_layout(project))
    elif "outer_layout" not in project and (
            any(isinstance(v, dict) and (v.get("kind") == "supported_rotation" or str(v.get("id", "")).startswith("outer_angle_")) for v in variables)
            or any(isinstance(b, dict) and str(b.get("group_id", "")).startswith("outer_angle_") for b in bodies)):
        errors.append("外側角度の設計変数に対応する回転設定がありません。")
    return errors
