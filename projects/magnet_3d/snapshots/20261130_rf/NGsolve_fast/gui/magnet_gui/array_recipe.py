"""Deterministic symmetric inner-array recipes, without FEM or CAD generation.

The recipe is the authoritative input; generated bodies are a derived view.
Coordinates are mm, angles degrees, Br a nonnegative magnitude in tesla.  Automatic
placement uses conservative pairwise clearance checks and never moves a world
site or an unmanaged magnet/yoke/ROI.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re

from .magnet_presets import MAGNET_PRESETS

VERSION = "inner-array/1.0"
MAX_BODIES = 2000
_ID = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")


def _finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _integer(x, low, high):
    return isinstance(x, int) and not isinstance(x, bool) and low <= x <= high


def _id(x):
    return isinstance(x, str) and bool(_ID.fullmatch(x))


def validate_recipe(recipe) -> list[str]:
    """Return user-facing structural errors; do not repair or coerce numbers."""
    e = []
    if not isinstance(recipe, dict):
        return ["配列条件はJSONオブジェクトで指定してください。"]
    if recipe.get("schema_version") != VERSION:
        e.append("配列条件の版は inner-array/1.0 が必要です。")
    if not _id(recipe.get("id")):
        e.append("配列IDは100字以内の英数字・_・-・.で指定してください。")
    try:
        json.dumps(recipe, allow_nan=False)
    except (ValueError, TypeError):
        e.append("配列条件に非有限数値またはJSONにできない値があります。")
    grid = recipe.get("grid", {})
    clearance = recipe.get("clearance", {})
    if not isinstance(grid, dict) or not isinstance(clearance, dict):
        return e+["格子または間隙の設定が不正です。"]
    for key in ("columns", "rows"):
        if not _integer(grid.get(key), 1, 100):
            e.append(f"grid.{key}: 1〜100の整数を入力してください。")
    for key in ("rotation_deg", "shear_deg", "origin_x_mm", "origin_z_mm", "lower_z_mm"):
        if not _finite(grid.get(key)):
            e.append(f"grid.{key}: 有限の数値が必要です。")
    if _finite(grid.get("shear_deg")) and abs(grid["shear_deg"]) >= 89:
        e.append("せん断角は -89 度より大きく、89 度未満にしてください。")
    for key in ("pitch_x_mm", "pitch_z_mm", "pitch_ratio"):
        if not _finite(grid.get(key)) or grid[key] <= 0:
            e.append(f"grid.{key}: 正の有限数が必要です。")
    for key in ("pitch_mode", "anchor_mode"):
        if grid.get(key) not in ("manual", "auto"):
            e.append(f"grid.{key}: manual または auto が必要です。")
    for key in ("minimum_mm", "extra_xz_mm", "extra_center_mm"):
        if not _finite(clearance.get(key)) or clearance[key] < 0:
            e.append(f"clearance.{key}: 0以上の有限数が必要です。")
    if _finite(clearance.get("minimum_mm")) and clearance["minimum_mm"] == 0:
        e.append("非接触を確保する最低隙間は0より大きくしてください。追加隙間とは別の基準値です。")
    if clearance.get("check_mode") not in ("current", "full_rotation"):
        e.append("間隙確認方式は current または full_rotation です。")

    collections = {}
    for key, maximum in (("types", 100), ("depth_profiles", 100), ("sites", 1000), ("angle_groups", 1000)):
        values = recipe.get(key)
        if not isinstance(values, list) or not values or len(values) > maximum:
            e.append(f"{key}: 1〜{maximum}件の一覧が必要です。")
            collections[key] = {}
            continue
        indexed = {}
        for v in values:
            if not isinstance(v, dict) or not _id(v.get("id")) or v["id"] in indexed:
                e.append(f"{key}: IDが不正または重複しています。")
                continue
            indexed[v["id"]] = v
        collections[key] = indexed
    for t in collections["types"].values():
        if t.get("kind") not in ("rectangle", "circle"):
            e.append(f"{t['id']}: 形状は rectangle または circle です。")
        required = ("width_mm", "height_mm") if t.get("kind") == "rectangle" else ("radius_mm",)
        for key in (*required, "mu_r"):
            if not _finite(t.get(key)) or t[key] <= 0:
                e.append(f"{t['id']}.{key}: 正の有限数が必要です。")
        if not _finite(t.get("Br_T")) or t["Br_T"] < 0:
            e.append(f"{t['id']}.Br_T: 0以上の有限数が必要です。0でも磁石の形状と透磁率は残ります。")
        if not isinstance(t.get("material_id"), str) or not t["material_id"]:
            e.append(f"{t['id']}: 材料IDが必要です。")
    minimum = clearance.get("minimum_mm", 0)
    for d in collections["depth_profiles"].values():
        if d.get("mode") not in ("span", "length"):
            e.append(f"{d['id']}: 奥行方式は span または length です。")
        if not _integer(d.get("count"), 1, 200):
            e.append(f"{d['id']}: 分割数は1〜200の整数です。")
        key = "span_mm" if d.get("mode") == "span" else "segment_length_mm"
        if not _finite(d.get(key)) or d[key] <= 0:
            e.append(f"{d['id']}.{key}: 正の有限数が必要です。")
        if not _finite(d.get("extra_gap_mm")) or d["extra_gap_mm"] < 0:
            e.append(f"{d['id']}: 奥行追加間隙は0以上です。")
        elif d.get("mode") == "span" and _finite(d.get("span_mm")) and _integer(d.get("count"), 1, 200) and _finite(minimum):
            if d["span_mm"]-(d["count"]-1)*(minimum+d["extra_gap_mm"]) <= 1e-7*d["count"]:
                e.append(f"{d['id']}: 全奥行に指定の分割数と間隙を収めると磁石長さがなくなります。")
    for group in collections["angle_groups"].values():
        gid = group["id"]
        for key in ("value_deg", "min_deg", "max_deg", "right_shape_offset_deg", "right_magnetization_offset_deg"):
            if not _finite(group.get(key)):
                e.append(f"{gid}.{key}: 有限の数値が必要です。")
        if all(_finite(group.get(k)) for k in ("value_deg", "min_deg", "max_deg")):
            if not group["min_deg"] <= group["value_deg"] <= group["max_deg"]:
                e.append(f"{gid}: 角度は設定した上下限内にしてください。")
        for key in ("right_shape_sign", "right_magnetization_sign"):
            if not _integer(group.get(key), -1, 1):
                e.append(f"{gid}.{key}: -1・0・1 のいずれかが必要です。")
        if not isinstance(group.get("fixed"), bool):
            e.append(f"{gid}: fixed は真偽値です。")
        if group.get("mode") not in ("coupled", "magnetization", "fixed"):
            e.append(f"{gid}: 回転方式が不正です。")
        if group.get("mode") == "magnetization" and group.get("right_shape_sign") != 0:
            e.append(f"{gid}: 磁化のみ回転では形状の角度係数を0にしてください。")
        if group.get("mode") == "fixed" and (group.get("right_shape_sign") != 0 or group.get("right_magnetization_sign") != 0):
            e.append(f"{gid}: 固定方式では形状・磁化の角度係数を0にし、角度をoffsetに保存してください。")
    active_count = 0
    cells = set()
    body_count = 0
    for site in collections["sites"].values():
        sid = site["id"]
        if not isinstance(site.get("enabled"), bool):
            e.append(f"{sid}: enabled は真偽値です。")
        mode = site.get("position_mode")
        if mode not in ("grid", "world", "local"):
            e.append(f"{sid}: 配置方式は grid/world/local です。")
        elif mode == "grid":
            if not _integer(site.get("i"), 0, 99) or not _integer(site.get("j"), 0, 99):
                e.append(f"{sid}: 格子番号は0以上の整数です。")
            elif _integer(grid.get("columns"), 1, 100) and _integer(grid.get("rows"), 1, 100):
                if site.get("enabled") and (site["i"] >= grid["columns"] or site["j"] >= grid["rows"]):
                    e.append(f"{sid}: 格子番号が列数/段数の範囲外です。")
                if site.get("enabled"):
                    cell = (site["i"], site["j"])
                    if cell in cells:
                        e.append(f"{sid}: 同じ格子セルを二重に有効化しています。")
                    cells.add(cell)
        else:
            for key in ("x_mm", "z_mm"):
                if not _finite(site.get(key)):
                    e.append(f"{sid}.{key}: 有限の数値が必要です。")
            if mode == "world" and _finite(site.get("x_mm")) and site["x_mm"] <= 0:
                e.append(f"{sid}: 右側world座標の x は0より大きい必要があります。")
        if site.get("type_id") not in collections["types"]:
            e.append(f"{sid}: 磁石種類への参照が不正です。")
        depth = collections["depth_profiles"].get(site.get("depth_id"))
        if depth is None:
            e.append(f"{sid}: 奥行プロファイルへの参照が不正です。")
        gids = site.get("angle_group_ids")
        if not isinstance(gids, list) or any(gid not in collections["angle_groups"] for gid in gids if isinstance(gid, str)) or any(not isinstance(gid, str) for gid in gids):
            e.append(f"{sid}: 角度群の参照一覧が不正です。")
        elif depth is not None and _integer(depth.get("count"), 1, 200) and len(gids) != (depth["count"]+1)//2:
            e.append(f"{sid}: 中心から外側への角度群は {(depth['count']+1)//2} 個必要です。")
        if "type_id_by_depth_group" in site:
            tids = site["type_id_by_depth_group"]
            if not isinstance(tids, list) or any(not isinstance(tid, str) or tid not in collections["types"] for tid in tids):
                e.append(f"{sid}: 奥行群ごとの磁石種類の参照が不正です。")
            elif depth is not None and _integer(depth.get("count"), 1, 200) and len(tids) != (depth["count"]+1)//2:
                e.append(f"{sid}: 奥行群ごとの磁石種類は {(depth['count']+1)//2} 個必要です。")
        if site.get("enabled"):
            active_count += 1
            if depth is not None and _integer(depth.get("count"), 1, 200):
                body_count += 2*depth["count"]
    if not active_count:
        e.append("少なくとも1セルを有効にしてください。")
    if body_count > MAX_BODIES:
        e.append(f"内側磁石の総数は {MAX_BODIES} 個以下にしてください。")
    managed = recipe.get("managed_body_ids")
    if not isinstance(managed, list) or any(not isinstance(v, str) or not v for v in managed):
        e.append("置換対象の部品ID一覧が不正です。")
    elif len(set(managed)) != len(managed):
        e.append("置換対象の部品IDが重複しています。")
    bindings = recipe.get("body_bindings")
    if not isinstance(bindings, dict):
        e.append("部品IDの対応表が不正です。")
    else:
        values = []
        for key, value in bindings.items():
            bits = key.split(":") if isinstance(key, str) else []
            if len(bits) != 3 or bits[0] not in collections["sites"] or bits[1] not in ("L", "R") or not bits[2].isdigit():
                e.append("部品IDの対応表に不明なセル/左右/分割番号があります。")
            if not isinstance(value, str) or not value:
                e.append("対応する部品IDは空でない文字列が必要です。")
            else:
                values.append(value)
        if len(values) != len(set(values)):
            e.append("複数の生成部品に同じ部品IDが割り当てられています。")
    return list(dict.fromkeys(e))


def _derived_profiles(recipe):
    profiles = {}
    minimum = recipe["clearance"]["minimum_mm"]
    for raw in recipe["depth_profiles"]:
        p = copy.deepcopy(raw)
        gap = minimum+p["extra_gap_mm"]
        count = p["count"]
        if p["mode"] == "span":
            length = (p["span_mm"]-(count-1)*gap)/count
            span = p["span_mm"]
        else:
            length = p["segment_length_mm"]
            span = count*length+(count-1)*gap
        p.update(segment_length_mm=length, span_mm=span, gap_mm=gap)
        p["intervals_mm"] = [[(k-(count-1)/2)*(length+gap)-length/2,
                               (k-(count-1)/2)*(length+gap)+length/2] for k in range(count)]
        profiles[p["id"]] = p
    return profiles


def _rotate(x, z, angle):
    c, s = math.cos(angle), math.sin(angle)
    return c*x-s*z, s*x+c*z


def _corners(width, height, theta):
    return [_rotate(x*width/2, z*height/2, theta) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def _footprint(t, group, clearance_mode):
    theta = math.radians(group["right_shape_sign"]*group["value_deg"]+group["right_shape_offset_deg"])
    rotating = not group["fixed"] and group["mode"] == "coupled" and group["right_shape_sign"] != 0
    radius = t["radius_mm"] if t["kind"] == "circle" else math.hypot(t["width_mm"], t["height_mm"])/2
    if t["kind"] == "circle" or (clearance_mode == "full_rotation" and rotating):
        return dict(kind="circle", radius=radius, hx=radius, hz=radius, theta=theta)
    polygon = _corners(t["width_mm"], t["height_mm"], theta)
    return dict(kind="polygon", polygon=polygon, hx=max(abs(v[0]) for v in polygon), hz=max(abs(v[1]) for v in polygon), theta=theta)


def _raw_site_center(site, grid):
    if site["position_mode"] == "world":
        return site["x_mm"], site["z_mm"]
    if site["position_mode"] == "grid":
        x, z = site["i"]*grid["pitch_x_mm"], site["j"]*grid["pitch_z_mm"]
    else:
        x, z = site["x_mm"], site["z_mm"]
    return _rotate(x+z*math.tan(math.radians(grid["shear_deg"])), z, math.radians(grid["rotation_deg"]))


def _position_records(recipe, profiles):
    """Records are also an independent geometry definition for auto pitch."""
    g = recipe["grid"]
    types = {t["id"]: t for t in recipe["types"]}
    groups = {v["id"]: v for v in recipe["angle_groups"]}
    mode = recipe["clearance"]["check_mode"]
    entries = []
    for site in recipe["sites"]:
        if not site["enabled"]:
            continue
        depth = profiles[site["depth_id"]]
        for k, interval in enumerate(depth["intervals_mm"]):
            index = int(math.floor(abs(k-(depth["count"]-1)/2)))
            group = groups[site["angle_group_ids"][index]]
            t = types[site.get("type_id_by_depth_group", [site["type_id"]]*len(site["angle_group_ids"]))[index]]
            foot = _footprint(t, group, mode)
            dx, dz = _raw_site_center(site, g)
            entries.append(dict(site=site, depth=depth, k=k, group=group, type=t, foot=foot,
                                dx=dx, dz=dz, interval=interval))
    if g["anchor_mode"] == "auto":
        central = recipe["clearance"]["minimum_mm"]+recipe["clearance"]["extra_xz_mm"]+recipe["clearance"]["extra_center_mm"]
        movable = [e for e in entries if e["site"]["position_mode"] != "world"]
        if not movable:
            raise ValueError("world固定座標のみのため、自動基準点を動かせません。手動基準点を選んでください。")
        g["origin_x_mm"] = max(e["foot"]["hx"]+central/2-e["dx"] for e in movable)
        g["origin_z_mm"] = max(g["lower_z_mm"]+e["foot"]["hz"]-e["dz"] for e in movable)
        for e in entries:
            if e["site"]["position_mode"] == "world" and (e["dx"]-e["foot"]["hx"] < central/2-1e-8 or e["dz"]-e["foot"]["hz"] < g["lower_z_mm"]-1e-8):
                raise ValueError(f"{e['site']['name'] if 'name' in e['site'] else e['site']['id']}: world固定座標が中央間隙/下端条件を満たしません。固定座標は自動移動しません。")
    records = []
    for entry in entries:
        site = entry["site"]
        x = entry["dx"]+(0 if site["position_mode"] == "world" else g["origin_x_mm"])
        z = entry["dz"]+(0 if site["position_mode"] == "world" else g["origin_z_mm"])
        if x <= 1e-9:
            raise ValueError(f"{site['id']}: 右側の中心がx=0を越えています。基準点・格子角・せん断を確認してください。")
        for side in ("L", "R"):
            r = dict(entry, side=side, x=-x if side == "L" else x, z=z)
            foot = copy.deepcopy(entry["foot"])
            if foot["kind"] == "polygon":
                foot["polygon"] = [[(-px if side == "L" else px)+r["x"], pz+z] for px, pz in foot["polygon"]]
            r["foot"] = foot
            r["bounds"] = [[r["x"]-foot["hx"], entry["interval"][0], z-foot["hz"]],
                           [r["x"]+foot["hx"], entry["interval"][1], z+foot["hz"]]]
            records.append(r)
    return records


def _point_segment(p, a, b):
    dx, dz = b[0]-a[0], b[1]-a[1]
    d2 = dx*dx+dz*dz
    t = max(0., min(1., ((p[0]-a[0])*dx+(p[1]-a[1])*dz)/d2))
    return math.hypot(p[0]-a[0]-t*dx, p[1]-a[1]-t*dz)


def _polygon_signed_distance(a, b):
    separated = False
    penetration = math.inf
    for poly in (a, b):
        for p, q in zip(poly, poly[1:]+poly[:1]):
            nx, nz = -(q[1]-p[1]), q[0]-p[0]
            length = math.hypot(nx, nz)
            nx, nz = nx/length, nz/length
            aa = [x*nx+z*nz for x, z in a]
            bb = [x*nx+z*nz for x, z in b]
            overlap = min(max(aa), max(bb))-max(min(aa), min(bb))
            if overlap < 0:
                separated = True
            penetration = min(penetration, overlap)
    if not separated:
        return -max(0., penetration)
    return min(_point_segment(p, u, v) for points, edges in ((a, b), (b, a)) for p in points for u, v in zip(edges, edges[1:]+edges[:1]))


def _circle_polygon(circle, polygon):
    center = (circle["x"], circle["z"])
    points = polygon["foot"]["polygon"]
    signs = []
    for a, b in zip(points, points[1:]+points[:1]):
        cross = (b[0]-a[0])*(center[1]-a[1])-(b[1]-a[1])*(center[0]-a[0])
        if abs(cross) > 1e-12:
            signs.append(cross > 0)
    inside = not signs or all(s == signs[0] for s in signs)
    edge = min(_point_segment(center, a, b) for a, b in zip(points, points[1:]+points[:1]))
    return (-edge if inside else edge)-circle["foot"]["radius"]


def _distance(a, b):
    fa, fb = a["foot"], b["foot"]
    if fa["kind"] == fb["kind"] == "circle":
        dxz = math.hypot(a["x"]-b["x"], a["z"]-b["z"])-fa["radius"]-fb["radius"]
    elif fa["kind"] == fb["kind"] == "polygon":
        dxz = _polygon_signed_distance(fa["polygon"], fb["polygon"])
    else:
        dxz = _circle_polygon(a, b) if fa["kind"] == "circle" else _circle_polygon(b, a)
    ia, ib = a["interval"], b["interval"]
    dy = max(ia[0]-ib[1], ib[0]-ia[1])
    if dxz > 0 or dy > 0:
        return math.hypot(max(0., dxz), max(0., dy))
    return -min(-dxz, -dy)


def _record_gap(recipe, a, b):
    c = recipe["clearance"]
    if a["site"]["id"] == b["site"]["id"] and a["side"] == b["side"]:
        return c["minimum_mm"]+a["depth"]["extra_gap_mm"]
    return c["minimum_mm"]+c["extra_xz_mm"]+(c["extra_center_mm"] if a["side"] != b["side"] else 0.)


def _pairs_ok(recipe, records):
    """Examine every pair or prove its bound; early exit on a definite failure."""
    for i, a in enumerate(records):
        for b in records[i+1:]:
            required = _record_gap(recipe, a, b)
            aa, bb = a["bounds"], b["bounds"]
            bound2 = sum(max(aa[0][k]-bb[1][k], bb[0][k]-aa[1][k], 0.)**2 for k in range(3))
            if bound2 > (required+1e-9)**2:
                continue
            distance = _distance(a, b)
            if distance < required-1e-9 or distance < -1e-9:
                return False, dict(site_a=a["site"]["id"], side_a=a["side"], segment_a=a["k"],
                                  site_b=b["site"]["id"], side_b=b["side"], segment_b=b["k"],
                                  distance_mm=distance, required_mm=required)
    return True, None


def _resolve_layout(recipe, profiles):
    g = recipe["grid"]
    warnings = []
    if g["pitch_mode"] == "manual":
        records = _position_records(recipe, profiles)
        ok, failure = _pairs_ok(recipe, records)
        if not ok:
            warnings.append("手動配置に要求間隙を満たさないペアがあります。プレビューのCAD診断を確認してください。")
        return records, warnings
    if any(s["enabled"] and s["position_mode"] == "world" for s in recipe["sites"]):
        raise ValueError("固定world例外を含む自動ピッチは使用できません。world座標は自動移動しないため、手動ピッチを指定するか例外をlocal座標へ変更してください。")
    if not any(s["enabled"] and s["position_mode"] == "grid" and (s["i"] or s["j"]) for s in recipe["sites"]):
        raise ValueError("有効セルにピッチで変化する位置がありません。自動ピッチの自由度がないため手動ピッチを使用してください。")
    ratio = g["pitch_ratio"]  # px / pz, as specified in the approved proposal
    def attempt(scale):
        g["pitch_x_mm"], g["pitch_z_mm"] = scale*ratio, scale
        try:
            candidate = _position_records(recipe, profiles)
        except ValueError:
            return None
        return candidate if _pairs_ok(recipe, candidate)[0] else None
    size = max((math.hypot(t["width_mm"], t["height_mm"]) if t["kind"] == "rectangle" else 2*t["radius_mm"]) for t in recipe["types"])
    high = max(1., size+recipe["clearance"]["minimum_mm"]+recipe["clearance"]["extra_xz_mm"])
    low, feasible = 0., None
    # A fixed anchor can make an overly large initial spacing invalid even
    # though a smaller interval is feasible (e.g. a rotated row near x=0).
    initial = high
    for fraction in (.125, .25, .375, .5, .625, .75, .875, 1.):
        trial = initial*fraction
        feasible = attempt(trial)
        if feasible is not None:
            high = trial
            break
        low = trial
    for _ in range(25):
        if feasible is not None:
            break
        feasible = attempt(high)
        if feasible is not None:
            break
        low, high = high, high*1.8
        if high > 1e6 or high*ratio > 1e6:
            break
    if feasible is None:
        raise ValueError("自動ピッチで成立する配置が見つかりません。固定基準点、local例外、中央間隙、分割間隙の競合を確認してください。")
    for _ in range(36):
        mid = (low+high)/2
        candidate = attempt(mid)
        if candidate is None:
            low = mid
        else:
            high, feasible = mid, candidate
    # Add a tiny geometric margin rather than relying on rounded UI numbers.
    # Preserve a known feasible upper candidate even for non-monotone local sites.
    final_scale = high+max(1e-7, high*1e-8)
    final = attempt(final_scale)
    if final is None:
        final = attempt(high)
    if final is None:
        raise ValueError("自動ピッチの最終再検査が成立しませんでした。条件を見直してください。")
    warnings.append("自動ピッチは固定の列/段比で全ペアを確認した安全側の配置です。最小寸法や大域最適は保証しません。外側磁石・ヨーク・ROIは別途CAD確認します。")
    return final, warnings


def _managed_eligible(body, project):
    if body.get("role") != "magnet":
        return False
    bid = body["id"]
    if bid.startswith("outer") or bid in ("mag_left", "mag_right"):
        return False
    if any(bid in (c.get("a"), c.get("b")) for c in project.get("contacts", [])):
        return False
    source = body.get("source_magnet") or {}
    if not isinstance(source, dict):
        source = {}
    if "outer_variable" in source or source.get("optimization_kind", "").startswith("fixed_shape_position"):
        return False
    existing = project.get("array_recipe", {})
    generated = body.get("array_recipe_id") == existing.get("id") and bid in existing.get("managed_body_ids", []) and bool(body.get("array_site_id"))
    named_cylinder = bid.startswith(("large_", "small_")) and isinstance(source.get("group"), int)
    return generated or "inner_variable" in source or bid.startswith(("inner", "mag_inner_")) or named_cylinder


def _stable_id(recipe_id, site_id, side, segment):
    payload = f"{recipe_id}:{site_id}:{side}:{segment}"
    digest = hashlib.sha256(payload.encode()).hexdigest()[:10]
    return f"inner_{site_id[:45]}_{side}_{segment}_{digest}"


def _known_unmanaged(body, project):
    if body.get("role") == "yoke":
        return True
    bid = body.get("id", "")
    source = body.get("source_magnet") or {}
    if not isinstance(source, dict):
        source = {}
    if bid.startswith("outer") or bid in ("mag_left", "mag_right") or "outer_variable" in source:
        return True
    yokes = {b["id"] for b in project.get("bodies", []) if b.get("role") == "yoke"}
    return any((c.get("a") == bid and c.get("b") in yokes) or (c.get("b") == bid and c.get("a") in yokes)
               for c in project.get("contacts", []))


def _build_bodies(project, recipe, records):
    old = {b["id"]: b for b in project.get("bodies", [])}
    managed = set(recipe["managed_body_ids"])
    bindings = recipe["body_bindings"]
    bodies, group_members = [], {}
    used = set()
    for r in records:
        site, t, group, side, k = r["site"], r["type"], r["group"], r["side"], r["k"]
        key = f"{site['id']}:{side}:{k}"
        bid = bindings.get(key, _stable_id(recipe["id"], site["id"], side, k))
        if bid in used or (bid in old and bid not in managed):
            raise ValueError(f"生成部品ID {bid} が置換対象外の部品、または別の生成部品と衝突します。")
        used.add(bid)
        bindings[key] = bid
        sigma = 1 if side == "R" else -1
        angle = sigma*(group["right_shape_sign"]*group["value_deg"]+group["right_shape_offset_deg"])
        ma = sigma*(group["right_magnetization_sign"]*group["value_deg"]+group["right_magnetization_offset_deg"])
        theta = math.radians(angle)
        geometry = dict(name=bid, y_interval_mm=list(r["interval"]))
        if t["kind"] == "rectangle":
            geometry.update(kind="prism", center_xz_mm=[r["x"], r["z"]], actual_angle_rad=theta,
                            vertices_mm=[[x+r["x"], z+r["z"]] for x, z in _corners(t["width_mm"], t["height_mm"], theta)])
        else:
            geometry.update(kind="cylinder", center_xz_mm=[r["x"], r["z"]], radius_mm=t["radius_mm"])
        fixed = group["fixed"] or group["mode"] == "fixed"
        mode = group["mode"]
        br = t["Br_T"]
        magnetic = [br*math.cos(math.radians(ma)), 0., br*math.sin(math.radians(ma))]
        previous = old.get(bid, {})
        body = dict(id=bid, name=previous.get("name", f"{site.get('name', site['id'])} {'左' if side == 'L' else '右'} {k+1}"),
                    role="magnet", geometry=geometry, material_id=t["material_id"],
                    magnetization=dict(Br_T=magnetic, material_id=t["material_id"], mu_r=t["mu_r"], mode=mode),
                    fixed=fixed, visible=previous.get("visible", True), group_id=group["id"],
                    rotation_sign=sigma*(group["right_magnetization_sign"] if mode == "magnetization" or t["kind"] == "circle" or group["right_shape_sign"] == 0 else group["right_shape_sign"]),
                    angle_rad=math.radians(ma) if mode == "magnetization" or t["kind"] == "circle" else theta, shape_angle_rad=theta,
                    array_recipe_id=recipe["id"], array_site_id=site["id"], array_side=side,
                    array_segment_index=k, array_depth_id=site["depth_id"], array_type_id=t["id"],
                    array_shape_variable=not fixed and group["mode"] == "coupled" and group["right_shape_sign"] != 0 and t["kind"] == "rectangle")
        if "source_magnet" in previous:
            body["source_magnet"] = copy.deepcopy(previous["source_magnet"])
        bodies.append(body)
        group_members.setdefault(group["id"], []).append(bid)
    return bodies, group_members


def generate_array(project, recipe):
    """Produce a new project candidate.  Manual collisions remain previewable."""
    errors = validate_recipe(recipe)
    if errors:
        raise ValueError(" / ".join(errors[:8]))
    r = copy.deepcopy(recipe)
    p = copy.deepcopy(project)
    current = {b["id"]: b for b in p.get("bodies", [])}
    managed = set(r["managed_body_ids"])
    if isinstance(project.get("array_recipe"), dict):
        expected_managed = set(project["array_recipe"].get("managed_body_ids", []))
        if any(b.get("array_recipe_id") == project["array_recipe"].get("id") and b["id"] not in expected_managed for b in current.values()):
            raise ValueError("既存配列の部品と管理対象一覧が不整合です。元の条件から読み直してください。")
        if {bid for bid, b in current.items() if _managed_eligible(b, project)} != expected_managed:
            raise ValueError("既存配列の内側磁石全体と管理対象一覧が一致しません。配列所属を外して磁石を残すことはできません。")
    else:
        expected_managed = {bid for bid, b in current.items() if _managed_eligible(b, project)}
    if managed != expected_managed:
        raise ValueError("配列の置換対象は現在の内側磁石全体と一致させてください。セルの削除はenabledで指定し、管理対象IDを直接削除しないでください。")
    for bid, body in current.items():
        if bid not in managed and not _known_unmanaged(body, project):
            raise ValueError(f"所属不明の未管理磁石 {bid} があります。内側磁石は配列セルで定義し、外側/支持部品は確認済みの元構成から読み込んでください。")
    for bid in managed:
        if bid not in current or not _managed_eligible(current[bid], project):
            raise ValueError(f"置換対象 {bid} は対応する内側磁石ではありません。外側磁石・接触部品・ヨークは変更できません。")
    for bid in r["body_bindings"].values():
        if bid in current and bid not in managed:
            raise ValueError(f"部品IDの対応表が置換対象外の {bid} を参照しています。")
    materials = {m["id"]: m for m in p.get("materials", [])}
    catalog_materials = {entry["material"]["id"]: entry["material"] for entry in MAGNET_PRESETS}
    for t in r["types"]:
        if t["material_id"] not in materials and t["material_id"] in catalog_materials:
            material = copy.deepcopy(catalog_materials[t["material_id"]])
            p.setdefault("materials", []).append(material)
            materials[material["id"]] = material
        if t["material_id"] not in materials or materials[t["material_id"]].get("kind") != "magnet":
            raise ValueError(f"{t['id']}: 登録済みの永久磁石材料を指定してください。")
    profiles = _derived_profiles(r)
    records, warnings = _resolve_layout(r, profiles)
    generated, groups = _build_bodies(p, r, records)
    if len(p.get("bodies", []))-len(managed)+len(generated) > MAX_BODIES:
        raise ValueError(f"外側磁石とヨークを含む総部品数は{MAX_BODIES}以下にしてください。")
    by_id = {b["id"]: b for b in generated}
    out = []
    for original in p.get("bodies", []):
        if original["id"] in managed:
            replacement = by_id.pop(original["id"], None)
            if replacement:
                out.append(replacement)
        else:
            out.append(original)
    out.extend(by_id.values())
    p["bodies"] = out
    variables = []
    for old in p.get("design_variables", []):
        if any(b in managed for b in old.get("body_ids", [])):
            v = copy.deepcopy(old)
            v["body_ids"] = [b for b in v["body_ids"] if b not in managed]
            if v["body_ids"]:
                variables.append(v)
        else:
            variables.append(old)
    retained_ids = {v["id"] for v in variables}
    for group in r["angle_groups"]:
        if group["id"] not in groups:
            continue
        if group["id"] in retained_ids:
            raise ValueError(f"角度群ID {group['id']} が外側/置換対象外の共有変数と衝突します。")
        variables.append(dict(id=group["id"], name=group.get("name", group["id"]), value_deg=group["value_deg"],
                              min_deg=group["min_deg"], max_deg=group["max_deg"], body_ids=groups[group["id"]],
                              fixed=group["fixed"] or group["mode"] == "fixed", kind="angle", optimization_enabled=False,
                              capability="editing_only_stage_2", array_recipe_id=r["id"]))
    p["design_variables"] = variables
    old_minimum = p.get("constraints", {}).get("minimum_gap_mm")
    new_minimum = r["clearance"]["minimum_mm"]
    p.setdefault("constraints", {})["minimum_gap_mm"] = new_minimum
    if "noncontact_gap_min_mm" in p["constraints"]:
        p["constraints"]["noncontact_gap_min_mm"] = new_minimum
    if _finite(old_minimum) and new_minimum < old_minimum:
        warnings.append(f"最低物理間隙を {old_minimum:g} mm から {new_minimum:g} mm へ明示変更しました。追加余裕とは別の制約変更です。")
    r["managed_body_ids"] = [b["id"] for b in generated]
    r["depth_profiles"] = [profiles[d["id"]] for d in r["depth_profiles"]]
    p["array_recipe"] = r
    p["revision"] = int(project.get("revision", 0))+1
    p["validation"] = dict(status="unverified_array_edit", reason="配列条件から再生成した候補です。現在配置のCAD検査と選択した角度範囲の確認が必要です。")
    p.setdefault("metadata", {}).update(edited=True, results_match_current_design=False,
                                        last_edit=dict(type="array_recipe", previous_revision=project.get("revision", 0)))
    p["metadata"].pop("all_angle_certificate", None)
    summary = dict(sites=sum(s["enabled"] for s in r["sites"]), inner_magnets=len(generated),
                   independent_angles=sum(not g["fixed"] and g["mode"] != "fixed" for g in r["angle_groups"] if g["id"] in groups),
                   pitch_x_mm=r["grid"]["pitch_x_mm"], pitch_z_mm=r["grid"]["pitch_z_mm"],
                   row_shift_mm=r["grid"]["pitch_z_mm"]*math.tan(math.radians(r["grid"]["shear_deg"])),
                   origin_x_mm=r["grid"]["origin_x_mm"], origin_z_mm=r["grid"]["origin_z_mm"],
                   depth_profiles=copy.deepcopy(list(profiles.values())), warnings=warnings,
                   clearance_mode=r["clearance"]["check_mode"], new_field_solves=0)
    return dict(project=p, recipe=r, summary=summary)


def required_pair_gap(project, body_a, body_b) -> float:
    """Persistent per-pair constraints, used by CAD and envelope validation."""
    base = float(project.get("constraints", {}).get("minimum_gap_mm", .5))
    r = project.get("array_recipe")
    if not isinstance(r, dict):
        return base
    managed = set(r.get("managed_body_ids", []))
    if any(b.get("id") not in managed or b.get("array_recipe_id") != r.get("id") for b in (body_a, body_b)):
        return base
    c = r["clearance"]
    if body_a.get("array_site_id") == body_b.get("array_site_id") and body_a.get("array_side") == body_b.get("array_side"):
        depth = next(d for d in r["depth_profiles"] if d["id"] == body_a["array_depth_id"])
        return float(c["minimum_mm"]+depth["extra_gap_mm"])
    return float(c["minimum_mm"]+c["extra_xz_mm"]+(c["extra_center_mm"] if body_a.get("array_side") != body_b.get("array_side") else 0.))


def _equal(a, b, tolerance=1e-8):
    if _finite(a) and _finite(b):
        return math.isclose(a, b, rel_tol=1e-12, abs_tol=tolerance)
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return set(a) == set(b) and all(_equal(a[k], b[k], tolerance) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_equal(x, y, tolerance) for x, y in zip(a, b))
    return a == b


def check_recipe_consistency(project) -> list[str]:
    """Regenerate authoritative bodies/variables; reject stale direct edits."""
    r = project.get("array_recipe")
    if r is None:
        return []
    errors = validate_recipe(r)
    if errors:
        return errors
    if not _equal(project.get("constraints", {}).get("minimum_gap_mm"), r["clearance"]["minimum_mm"]):
        errors.append("配列の最低間隙とプロジェクトの最低間隙が一致しません。")
    alias = project.get("constraints", {}).get("noncontact_gap_min_mm")
    if alias is not None and not _equal(alias, r["clearance"]["minimum_mm"]):
        errors.append("最低間隙の互換項目が配列条件と一致しません。")
    try:
        regenerated = generate_array(project, r)["project"]
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return errors+["配列を再生成できません: "+str(exc)]
    managed = set(r["managed_body_ids"])
    expected = set(regenerated["array_recipe"]["managed_body_ids"])
    if managed != expected:
        errors.append("配列の置換対象ID一覧と有効セルの生成部品が一致しません。")
    bodies = {b["id"]: b for b in project.get("bodies", [])}
    truth = {b["id"]: b for b in regenerated["bodies"]}
    fields = ("role", "geometry", "material_id", "magnetization", "fixed", "group_id", "rotation_sign", "angle_rad", "shape_angle_rad",
              "array_recipe_id", "array_site_id", "array_side", "array_segment_index", "array_depth_id", "array_type_id", "array_shape_variable")
    for bid in sorted(expected):
        if bid not in bodies:
            errors.append(f"配列から生成される部品 {bid} がありません。")
            continue
        if any(not _equal(bodies[bid].get(k), truth[bid].get(k), 1e-12 if k in ("magnetization", "angle_rad", "shape_angle_rad") else 1e-8) for k in fields):
            errors.append(f"部品 {bid} が配列条件と一致しません。配列から再生成してください。")
    for body in project.get("bodies", []):
        if body.get("array_recipe_id") == r["id"] and body["id"] not in managed:
            errors.append(f"部品 {body['id']} の配列所属と置換対象一覧が一致しません。")
    var_fields = ("id", "value_deg", "min_deg", "max_deg", "body_ids", "fixed", "kind", "optimization_enabled", "array_recipe_id")
    actual_vars = {v["id"]: v for v in project.get("design_variables", [])}
    expected_var_ids = {truth[bid]["group_id"] for bid in expected}
    actual_var_ids = {v["id"] for v in project.get("design_variables", [])
                      if v.get("array_recipe_id") == r["id"] or any(b in managed for b in v.get("body_ids", []))}
    if actual_var_ids != expected_var_ids:
        errors.append("配列に関連する共有変数の集合が、有効セルの角度群と一致しません。")
    for v in regenerated.get("design_variables", []):
        if v.get("array_recipe_id") == r["id"]:
            if v["id"] not in actual_vars or any(not _equal(actual_vars[v["id"]].get(k), v.get(k)) for k in var_fields):
                errors.append(f"共有角度 {v['id']} と配列の角度群/対象部品が一致しません。")
    if not _equal(r["grid"], regenerated["array_recipe"]["grid"]):
        errors.append("配列の自動ピッチ/基準点が再生成値と一致しません。")
    if not _equal(r["body_bindings"], regenerated["array_recipe"]["body_bindings"]):
        errors.append("生成部品のID対応表が不足または不整合です。")
    if not _equal(r["depth_profiles"], regenerated["array_recipe"]["depth_profiles"]):
        errors.append("奥行プロファイルの導出寸法が配列条件と一致しません。")
    return list(dict.fromkeys(errors))
