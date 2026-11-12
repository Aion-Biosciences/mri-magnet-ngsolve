"""Lossless, read-only migration of saved symmetric inner arrays.

This adapter recovers explicit generation rules from the current accepted
project.  It never imports a run's Python, changes source evidence, builds a
mesh, or evaluates a magnetic field.  Unsupported asymmetry is an error rather
than an invitation to silently mirror or average the design.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re

TOL_MM = 2e-8
TOL_BR = 2e-10


def _fail(message):
    raise ValueError("配列レシピへ変換できません: " + message)


def _near(a, b, tol=TOL_MM):
    return abs(float(a) - float(b)) <= tol


def _same_vector(a, b, tol=TOL_MM):
    return len(a) == len(b) and all(_near(x, y, tol) for x, y in zip(a, b))


def _wrap(degrees):
    v = (degrees + 180.0) % 360.0 - 180.0
    return 0.0 if abs(v) < 1e-10 else v


def _same_angle(a, b):
    return abs(_wrap(a-b)) < 1e-7


def _center(body):
    g = body["geometry"]
    if g.get("kind") == "cylinder":
        x, z = g["center_xz_mm"]
    elif g.get("kind") == "prism" and len(g.get("vertices_mm", [])) == 4:
        x, z = [sum(v[i] for v in g["vertices_mm"])/4 for i in (0, 1)]
    else:
        _fail(f"{body['id']}: 内側配列は4頂点の矩形角柱またはY軸円柱に対応しています。")
    return [float(x), float(z)]


def _angle_and_size(body):
    """Return actual rectangle orientation and side lengths, not Br angle."""
    g = body["geometry"]
    if g.get("kind") == "cylinder":
        radius = float(g["radius_mm"])
        if not radius > 0:
            _fail(f"{body['id']}: 円柱半径が正ではありません。")
        return 0.0, radius*2, radius*2, radius
    p = g["vertices_mm"]
    cx, cz = _center(body)
    preferred = body.get("shape_angle_rad", g.get("actual_angle_rad", body.get("angle_rad")))
    candidates = []
    if preferred is not None:
        candidates.append(float(preferred))
    candidates.extend(math.atan2(b[1]-a[1], b[0]-a[0]) for a,b in zip(p,p[1:]+p[:1]))
    for angle in candidates:
        c, s = math.cos(angle), math.sin(angle)
        local = [[(x-cx)*c+(z-cz)*s, -(x-cx)*s+(z-cz)*c] for x,z in p]
        xmin, xmax = min(v[0] for v in local), max(v[0] for v in local)
        zmin, zmax = min(v[1] for v in local), max(v[1] for v in local)
        expected = [[x,z] for x in (xmin,xmax) for z in (zmin,zmax)]
        if xmax-xmin > TOL_MM and zmax-zmin > TOL_MM and _vertices_equal(local,expected):
            return angle, xmax-xmin, zmax-zmin, (xmax-xmin)/2
    _fail(f"{body['id']}: 断面が矩形ではありません。多角形の形状を矩形へ置換しません。")


def _vertices_equal(a, b, reflect=False):
    if len(a) != len(b):
        return False
    transformed = [[-p[0] if reflect else p[0], p[1]] for p in b]
    remaining = list(transformed)
    for p in a:
        match = next((j for j, q in enumerate(remaining) if _same_vector(p, q)), None)
        if match is None:
            return False
        remaining.pop(match)
    return not remaining


def _shape_equal(a, b, reflect=False):
    ga, gb = a["geometry"], b["geometry"]
    if ga.get("kind") != gb.get("kind") or not _same_vector(ga["y_interval_mm"], gb["y_interval_mm"]):
        return False
    if ga["kind"] == "cylinder":
        cb = gb["center_xz_mm"]
        return _near(ga["radius_mm"],gb["radius_mm"]) and _same_vector(ga["center_xz_mm"], [-cb[0] if reflect else cb[0], cb[1]])
    return _vertices_equal(ga["vertices_mm"], gb["vertices_mm"], reflect)


def _material_info(body):
    m = body.get("magnetization", {})
    br = m.get("Br_T")
    if not isinstance(br, list) or len(br) != 3 or not all(isinstance(v,(int,float)) and math.isfinite(v) for v in br):
        _fail(f"{body['id']}: 有限な3成分の磁化が必要です。")
    if abs(br[1]) > 1e-12:
        _fail(f"{body['id']}: この配列規則はXZ面内磁化だけに対応します。Byをゼロへ変更しません。")
    magnitude = math.hypot(br[0],br[2])
    material = m.get("material_id", body.get("material_id"))
    mu = m.get("mu_r")
    if not material or not isinstance(mu,(int,float)) or not math.isfinite(mu) or mu <= 0:
        _fail(f"{body['id']}: 材料または比透磁率を確認できません。")
    return material, float(mu), magnitude


def _type_matches(a, b):
    return (a["kind"] == b["kind"] and a["material_id"] == b["material_id"]
            and _near(a["mu_r"],b["mu_r"],1e-12) and _near(a["Br_T"],b["Br_T"],TOL_BR)
            and (a["Br_T"] == 0) == (b["Br_T"] == 0)
            and all(_near(a[k],b[k]) for k in ("width_mm","height_mm","radius_mm")))


def _register_type(body, types):
    _,width,height,radius = _angle_and_size(body)
    material,mu,br = _material_info(body)
    typ = dict(kind="circle" if body["geometry"]["kind"] == "cylinder" else "rectangle",
               width_mm=width,height_mm=height,radius_mm=radius,material_id=material,mu_r=mu,Br_T=br)
    existing = next((t for t in types if _type_matches(t,typ)),None)
    if existing is not None:
        return existing["id"]
    tid = f"type_{len(types)+1}"
    typ.update(id=tid,name=(f"φ{radius*2:g} mm" if typ["kind"] == "circle" else f"{width:g} × {height:g} mm角柱")+f" / {material}"+(" / Br=0" if br == 0 else ""))
    types.append(typ)
    return tid


def _site_id(body, used):
    name = re.sub(r"_R_(?:s)?\d+$", "", body["id"])
    name = re.sub(r"^inner3?_", "", name)
    name = re.sub(r"[^A-Za-z0-9_-]", "_", name).strip("_") or "site"
    base, index = name, 1
    while name in used:
        index += 1
        name = f"{base}_{index}"
    used.add(name)
    return name


def _profile(intervals, minimum, profiles):
    count = len(intervals)
    length = intervals[0][1]-intervals[0][0]
    if length <= 0 or not all(_near(hi-lo,length) for lo,hi in intervals):
        _fail("同じサイトの奥行分割長が均一ではありません。")
    lo, hi = intervals[0][0], intervals[-1][1]
    if not _near(lo, -hi):
        _fail("奥行配列の中心がY=0ではありません。位置を移して変換しません。")
    gaps = [intervals[k+1][0]-intervals[k][1] for k in range(count-1)]
    gap = gaps[0] if gaps else minimum
    if gaps and not all(_near(g,gap) for g in gaps):
        _fail("同じサイトの奥行分割間隙が均一ではありません。")
    if gap < minimum-TOL_MM:
        _fail("保存された分割間隙が現在の最小隙間制約を満たしません。間隙を増やして変換しません。")
    for p in profiles:
        if p["count"] == count and _near(p["span_mm"],hi-lo) and _near(p["segment_length_mm"],length) and _near(p["extra_gap_mm"],gap-minimum):
            return p["id"]
    pid = f"depth_{count}_{len(profiles)+1}"
    profiles.append(dict(id=pid, name=f"{count}分割 / 長さ {length:g} mm / 隙間 {gap:g} mm",
                         mode="span",span_mm=hi-lo,count=count,segment_length_mm=length,
                         extra_gap_mm=max(0.0,gap-minimum)))
    return pid


def _group_rule(right, left, variable, variable_id):
    mode = right.get("magnetization", {}).get("mode", "coupled")
    if mode not in ("fixed", "coupled", "magnetization") or mode != left.get("magnetization", {}).get("mode", "coupled"):
        _fail(f"{right['id']}: 左右で磁化/本体回転の方式が異なります。")
    fixed = bool(right.get("fixed"))
    if fixed != bool(left.get("fixed")):
        _fail(f"{right['id']}: 左右の固定設定が異なります。")
    angle, _, _, _ = _angle_and_size(right)
    mag = right["magnetization"]["Br_T"]
    mag_angle = math.degrees(math.atan2(mag[2],mag[0]))
    zero_br = math.hypot(mag[0],mag[2]) == 0
    if zero_br:
        # atan2 of signed zeros carries no physical orientation. Keep the
        # saved body angle for this dormant direction; Br remains zero for
        # every value of the angle. A migration warning makes its later
        # activation an explicit user choice.
        stored = right.get("angle_rad")
        if isinstance(stored,(int,float)) and math.isfinite(stored):
            mag_angle = math.degrees(stored)
        else:
            _fail(f"{right['id']}: ゼロBr部品の元の方向角がありません。方向を指定してから変換してください。")
    if variable is None:
        if not fixed and mode != "fixed":
            _fail(f"{right['id']}: 元の共有角がありません。独立した磁石を勝手に連動させません。")
        variable = dict(id=variable_id,name=right["name"]+" 固定",value_deg=0,min_deg=0,max_deg=0,fixed=True)
    q = variable["value_deg"]
    sign = right.get("rotation_sign", 1)
    if sign not in (-1,1):
        _fail(f"{right['id']}: 共有角の回転符号が未対応です。")
    if mode != "fixed" and left.get("rotation_sign", 1) != -sign:
        _fail(f"{right['id']}: 左右の共有角の回転符号が鏡映規則と一致しません。現在角だけを合わせて回転則を変更しません。")
    shape_sign = 0 if mode in ("fixed","magnetization") or right["geometry"]["kind"] == "cylinder" else sign
    mag_sign = 0 if mode == "fixed" else sign
    return dict(id=variable_id, name=variable.get("name", variable_id),value_deg=q,
                min_deg=variable["min_deg"],max_deg=variable["max_deg"],fixed=fixed or bool(variable.get("fixed")), mode=mode,
                right_shape_sign=shape_sign,right_shape_offset_deg=_wrap(math.degrees(angle)-shape_sign*q),
                right_magnetization_sign=mag_sign,right_magnetization_offset_deg=_wrap(mag_angle-mag_sign*q))


def _same_rule(a,b):
    return (all(a[k] == b[k] for k in ("id","value_deg","min_deg","max_deg","fixed","mode","right_shape_sign","right_magnetization_sign"))
            and all(_same_angle(a[k],b[k]) for k in ("right_shape_offset_deg","right_magnetization_offset_deg")))


def _replay_check(project, generated, managed):
    original = {b["id"]:b for b in project["bodies"]}
    expanded = {b["id"]:b for b in generated["bodies"]}
    if set(original) != set(expanded):
        _fail("再展開した部品ID/個数が元の設計と一致しません。")
    managed = set(managed)
    for bid, body in original.items():
        new = expanded[bid]
        if bid not in managed:
            if body != new:
                _fail(f"{bid}: 配列対象外の部品が変更されました。")
            continue
        if not _shape_equal(body,new):
            _fail(f"{bid}: 再展開した形状が保存形状と一致しません。")
        if not _same_vector(body["magnetization"]["Br_T"],new["magnetization"]["Br_T"],TOL_BR):
            _fail(f"{bid}: 再展開した磁化が保存磁化と一致しません。")
        if body["magnetization"]["material_id"] != new["magnetization"]["material_id"] or not _near(body["magnetization"]["mu_r"],new["magnetization"]["mu_r"],1e-12):
            _fail(f"{bid}: 再展開で材料が変わりました。")
        if body["magnetization"]["mode"] != new["magnetization"]["mode"]:
            _fail(f"{bid}: 再展開で磁化/本体回転の方式が変わりました。")
        if body["magnetization"]["mode"] != "fixed" and body.get("rotation_sign",1) != new.get("rotation_sign",1):
            _fail(f"{bid}: 再展開で共有角の回転符号が変わりました。")
        if bool(body.get("fixed")) != bool(new.get("fixed")):
            _fail(f"{bid}: 再展開で固定設定が変わりました。")
        if body.get("group_id") is not None and body.get("group_id") != new.get("group_id"):
            _fail(f"{bid}: 再展開で元の共有変数IDが変わりました。")
    for key in ("roi","objective","materials","numerics","contacts","constraints"):
        if project.get(key) != generated.get(key):
            _fail(f"{key}: 配列以外の物理・数値条件が変わりました。")
    new_variables = {v["id"]:v for v in generated.get("design_variables",[])}
    for variable in project.get("design_variables",[]):
        new = new_variables.get(variable["id"])
        if new is None:
            _fail(f"{variable['id']}: 元の共有変数が失われました。")
        members = set(variable.get("body_ids",[]))
        if not members & managed:
            if variable != new:
                _fail(f"{variable['id']}: 配列対象外の共有変数が変更されました。")
            continue
        if members != set(new.get("body_ids",[])) or any(
                variable.get(key) != new.get(key) for key in ("value_deg","min_deg","max_deg","fixed")):
            _fail(f"{variable['id']}: 再展開で角度・上下限・固定設定・共有対象が変わりました。")


def initialize_recipe(project):
    """Return an unchanged existing recipe or a verified lossless migration.

    Returns {recipe, summary, warnings}. The input project is never modified.
    A geometric round trip is mandatory before a new recipe is offered.
    """
    from .array_recipe import generate_array, validate_recipe

    if project.get("array_recipe") is not None:
        recipe = copy.deepcopy(project["array_recipe"])
        errors = validate_recipe(recipe)
        if errors:
            _fail("保存レシピが不正です: "+" / ".join(errors[:3]))
        generated = generate_array(project,recipe)
        return dict(recipe=recipe,summary=generated["summary"],warnings=[])

    bodies = project.get("bodies", [])
    contact_ids = {c.get(k) for c in project.get("contacts", []) for k in ("a","b")}
    inner = [b for b in bodies if b.get("role") == "magnet" and b["id"] not in contact_ids
             and not b["id"].startswith("outer") and b["id"] not in ("mag_left","mag_right")]
    if not inner:
        _fail("配列にできる内側磁石がありません。外側支持磁石とヨークは対象外です。")
    variables = {v["id"]:v for v in project.get("design_variables", [])}
    minimum = project.get("constraints", {}).get("minimum_gap_mm")
    if not isinstance(minimum,(int,float)) or not math.isfinite(minimum) or minimum < 0:
        _fail("最小隙間制約を確認できません。")
    managed_ids = [b["id"] for b in inner]
    managed_set = set(managed_ids)
    for variable in variables.values():
        ids = set(variable.get("body_ids", []))
        if ids & managed_set and ids-managed_set:
            _fail(f"{variable['id']}: 内側と配列対象外の部品が同じ共有変数に属します。")
    right, left = [], []
    for b in inner:
        x,z = _center(b)
        _material_info(b)
        if abs(x) <= TOL_MM:
            _fail(f"{b['id']}: 中央X=0のセルは初版の左右展開に対応していません。")
        (right if x > 0 else left).append(b)
    if len(right) != len(left):
        _fail("左右の内側磁石数が一致しません。欠けた磁石を追加して変換しません。")
    clusters = []
    for b in sorted(right,key=lambda x:(_center(x)[1],_center(x)[0],x["geometry"]["y_interval_mm"][0])):
        center = _center(b)
        cluster = next((s for s in clusters if _same_vector(s["center"],center)), None)
        if cluster is None:
            cluster = dict(center=center,bodies=[])
            clusters.append(cluster)
        cluster["bodies"].append(b)
    used_left, used_site_ids = set(), set()
    types, profiles, sites, groups, bindings = [], [], [], {}, {}
    for cluster in clusters:
        rs = sorted(cluster["bodies"],key=lambda b:b["geometry"]["y_interval_mm"][0])
        first = rs[0]
        sid = _site_id(first,used_site_ids)
        pid = _profile([b["geometry"]["y_interval_mm"] for b in rs],minimum,profiles)
        count = len(rs)
        angle_ids = [None]*((count+1)//2)
        type_ids = [None]*((count+1)//2)
        for k, b in enumerate(rs):
            matches = [a for a in left if a["id"] not in used_left and _shape_equal(a,b,reflect=True)]
            if len(matches) != 1:
                _fail(f"{b['id']}: 左右鏡映した形状の相手を一意に確認できません。")
            peer = matches[0]
            used_left.add(peer["id"])
            mb,mp = b["magnetization"],peer["magnetization"]
            if not _same_vector(mp["Br_T"],[mb["Br_T"][0],0.,-mb["Br_T"][2]],TOL_BR):
                _fail(f"{b['id']}: 左右磁化はBx同一・Bz反転の規則と一致しません。")
            material,mu,br = _material_info(b)
            peer_material,peer_mu,peer_br = _material_info(peer)
            if material != peer_material or not _near(mu,peer_mu,1e-12) or not _near(br,peer_br,TOL_BR) or (br == 0) != (peer_br == 0):
                _fail(f"{b['id']}: 左右で材料・Br強度が異なります。")
            tid = _register_type(b,types)
            gid = b.get("group_id")
            if gid != peer.get("group_id"):
                _fail(f"{b['id']}: 左右の角度共有関係が異なります。独立角を共有へ変更しません。")
            depth_group = int(math.floor(abs(k-(count-1)/2)))
            if gid is None:
                gid = f"fixed_{sid}_{depth_group}"
            rule = _group_rule(b,peer,variables.get(gid),gid)
            if gid in groups and not _same_rule(groups[gid],rule):
                _fail(f"{gid}: 前後の共有角・形状/磁化の関係が一致しません。")
            groups[gid] = rule
            if angle_ids[depth_group] not in (None,gid):
                _fail(f"{sid}: 前後対称の区間で共有変数IDが異なります。")
            angle_ids[depth_group] = gid
            if type_ids[depth_group] not in (None,tid):
                _fail(f"{sid}: 前後対称の区間で断面・材料・Br強度が異なります。")
            type_ids[depth_group] = tid
            bindings[f"{sid}:R:{k}"] = b["id"]
            bindings[f"{sid}:L:{k}"] = peer["id"]
        if any(g is None for g in angle_ids):
            _fail(f"{sid}: 奥行共有変数に欠落があります。")
        site = dict(id=sid,name=sid,enabled=True,position_mode="world",i=0,j=0,
                    x_mm=cluster["center"][0],z_mm=cluster["center"][1],type_id=type_ids[0],depth_id=pid,angle_group_ids=angle_ids)
        if len(set(type_ids)) > 1:
            site["type_id_by_depth_group"] = type_ids
        sites.append(site)
    if len(used_left) != len(left):
        _fail("展開対象に対応しない左側磁石が残りました。")
    grid = dict(columns=1,rows=1,rotation_deg=0.,shear_deg=0.,pitch_mode="manual",
                pitch_x_mm=7.6,pitch_z_mm=7.6,pitch_ratio=1.,anchor_mode="manual",
                origin_x_mm=0.,origin_z_mm=0.,lower_z_mm=1.)
    warnings = []
    zero_bodies = [b["id"] for b in inner if _material_info(b)[2] == 0]
    if zero_bodies:
        warnings.append("Br=0の区間を形状・比透磁率・共有角とともに保持しました。Brを正に変更するときは、保存された方向角を確認して明示的に設定してください。")
    if any("type_id_by_depth_group" in s for s in sites):
        warnings.append("奥行区間ごとに型/Brが異なるサイトは、中心から外側への奥行別型で保持しています。")
    # Recognize the established 98-magnet lattice only after checking its actual
    # centers and types; the filename and historical metadata are not proof.
    type_by_id = {t["id"]:t for t in types}
    profile_by_id = {p["id"]:p for p in profiles}
    fives = [s for s in sites if type_by_id[s["type_id"]]["kind"] == "rectangle"
             and _near(type_by_id[s["type_id"]]["width_mm"],5) and _near(type_by_id[s["type_id"]]["height_mm"],5)
             and profile_by_id[s["depth_id"]]["count"] == 5]
    threes = [s for s in sites if type_by_id[s["type_id"]]["kind"] == "rectangle"
              and _near(type_by_id[s["type_id"]]["width_mm"],3) and _near(type_by_id[s["type_id"]]["height_mm"],3)
              and profile_by_id[s["depth_id"]]["count"] == 6]
    standard = len(inner) == 96 and len(fives) == 6 and len(threes) == 3
    if standard:
        for s in fives:
            j = round((s["z_mm"]-4.55)/7.6)
            i = round((s["x_mm"]-8.3-j*7.6*math.tan(math.radians(13)))/7.6)
            if i not in (0,1) or j not in (0,1,2) or not _same_vector([s["x_mm"],s["z_mm"]], [8.3+i*7.6+j*7.6*math.tan(math.radians(13)),4.55+j*7.6]):
                standard = False
                break
    if standard:
        grid.update(columns=2,rows=3,shear_deg=13.,origin_x_mm=8.3,origin_z_mm=4.55)
        for s in fives:
            j = round((s["z_mm"]-4.55)/7.6)
            i = round((s["x_mm"]-8.3-j*7.6*math.tan(math.radians(13)))/7.6)
            s.update(position_mode="grid",i=i,j=j)
        warnings.append("5 mm角6サイトは13°の中心位置せん断格子、3 mm角3サイトは既存座標を保つ追加worldサイトです。")
    else:
        warnings.append("既存の左右対称配置をworldサイトとして保持しました。格子回転・せん断はworldサイトを移動しません。")
    recipe = dict(schema_version="inner-array/1.0",id="inner_array",grid=grid,
                  clearance=dict(minimum_mm=minimum,extra_xz_mm=0.,extra_center_mm=0.,check_mode="current"),
                  types=types,depth_profiles=profiles,sites=sites,angle_groups=list(groups.values()),
                  managed_body_ids=managed_ids,body_bindings=bindings,
                  migration=dict(kind="98_magnet_lattice" if standard else "symmetric_world_sites",
                                 source_run_id=project.get("source",{}).get("run_id"),
                                 source_case_hash=project.get("source",{}).get("hash"),
                                 source_project_geometry_hash=hashlib.sha256(json.dumps(
                                     [b for b in bodies if b["id"] in managed_set],sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest(),
                                 managed_inner_magnets=len(inner),sites=len(sites),independent_angles=len(groups),
                                 zero_Br_body_ids=zero_bodies,
                                 source_geometry_tolerance_mm=TOL_MM,source_Br_tolerance_T=TOL_BR,
                                 magnetic_rule="L=(R_Bx,0,-R_Bz); front/back same vector; no field-domain reduction",
                                 warnings=copy.deepcopy(warnings)))
    errors = validate_recipe(recipe)
    if errors:
        _fail("生成規則が不正です: "+" / ".join(errors[:4]))
    generated = generate_array(project,recipe)
    _replay_check(project,generated["project"],managed_ids)
    recipe["migration"]["roundtrip_verified"] = True
    return dict(recipe=recipe,summary=generated["summary"],warnings=warnings)
