"""Pure yoke refitting from actual outer support faces, without CAD or FEM.

The follow profile consists of a continuous rectangular base, the original
central top face, and separate straight-sided supports. Existing axial slots
stay open above the original base top. Arc supports intentionally become
straight-sided supports; this is reported to the caller. All coordinates are mm.
"""
from __future__ import annotations

import copy
import math

from .outer_magnets import OuterMagnetError, _canonical, _frame, normalize_yoke_settings

TOL = 1e-7
PROFILE = "straight_supports_with_continuous_base"
CIRCULAR_PROFILE = "circular_supports_radius_equals_magnet_width"


class YokeFitError(OuterMagnetError):
    pass


def _number(v, label):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise YokeFitError(f"{label}: 有限の数値が必要です。")
    return float(v)


def _interval(v, label):
    if not isinstance(v, (list, tuple)) or len(v) != 2:
        raise YokeFitError(f"{label}: 2成分が必要です。")
    lo, hi = [_number(x, label) for x in v]
    if hi-lo <= 1e-10:
        raise YokeFitError(f"{label}: 区間が退化しています。")
    return [lo, hi]


def _polygon(g):
    if g.get("kind") != "prism":
        raise YokeFitError("直線角柱以外の断面です。")
    p = g.get("vertices_mm")
    if not isinstance(p, (list, tuple)) or not 3 <= len(p) <= 32:
        raise YokeFitError("ヨークの多角形頂点が不正です。")
    points = []
    for v in p:
        if not isinstance(v, (list, tuple)) or len(v) != 2:
            raise YokeFitError("ヨークの頂点はXZの2成分が必要です。")
        points.append([_number(x, "ヨーク頂点") for x in v])
    _interval(g.get("y_interval_mm"), "ヨークの奥行")
    area = sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(points, points[1:]+points[:1]))
    if abs(area) < 1e-10:
        raise YokeFitError("ヨークの断面積が退化しています。")
    def orient(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    edges = list(zip(points, points[1:]+points[:1]))
    for i, (a, b) in enumerate(edges):
        if math.dist(a,b) < 1e-10:
            raise YokeFitError("ヨークの辺が退化しています。")
        for j, (c,d) in enumerate(edges[i+1:],i+1):
            if j == i+1 or (i == 0 and j == len(edges)-1):
                continue
            # Inclusive segment intersection also rejects non-adjacent touches.
            if (max(min(a[0],b[0]),min(c[0],d[0])) <= min(max(a[0],b[0]),max(c[0],d[0]))+1e-10
                    and max(min(a[1],b[1]),min(c[1],d[1])) <= min(max(a[1],b[1]),max(c[1],d[1]))+1e-10
                    and orient(a,b,c)*orient(a,b,d) <= 1e-20
                    and orient(c,d,a)*orient(c,d,b) <= 1e-20):
                raise YokeFitError("ヨークの断面に自己交差があります。")
    # Known profiles are convex. Reject unknown concave/self-crossing outlines
    # rather than silently rebuilding a pocket or slot represented in XZ.
    turns = []
    for i, a in enumerate(points):
        b, c = points[(i+1) % len(points)], points[(i+2) % len(points)]
        cross = (b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])
        if abs(cross) > 1e-9:
            turns.append(cross > 0)
    if not turns or len(set(turns)) != 1:
        raise YokeFitError("凹部・未知の切欠きのあるヨークは自動追従できません。")
    return points


def _rectangle(g):
    p = _polygon(g)
    if len(p) != 4:
        raise YokeFitError("中央板と基板は軸に平行な矩形断面が必要です。")
    xs, zs = sorted(set(x for x, _ in p)), sorted(set(z for _, z in p))
    if len(xs) != 2 or len(zs) != 2 or set(map(tuple, p)) != {(x, z) for x in xs for z in zs}:
        raise YokeFitError("中央板と基板は軸に平行な矩形断面が必要です。")
    if abs(xs[0]+xs[1]) > TOL or xs[1] <= 0:
        raise YokeFitError("中央板と基板の左右対称を確認できません。")
    return xs[1], zs[0], zs[1]


def _flatten(g):
    if g.get("kind") == "union":
        parts = g.get("parts")
        if not isinstance(parts, list) or not parts or len(parts) > 64:
            raise YokeFitError("ヨーク部品数が不正です。")
        return [leaf for part in parts for leaf in _flatten(part)]
    return [g]


def _outer(project):
    groups, frames = _canonical(project)
    yoke_ids = {g["support_id"] for g in groups}
    if len(yoke_ids) != 1:
        raise YokeFitError("複数ヨークに分かれた支持の自動追従には対応していません。")
    yokes = [b for b in project["bodies"] if b["role"] == "yoke"]
    if len(yokes) != 1 or yokes[0]["id"] not in yoke_ids:
        raise YokeFitError("対応する単一ヨークを一意に確認できません。")
    return yokes[0], frames


def _symmetric_leaves(leaves):
    """Recognize symmetry from coordinates, never from the part names alone."""
    def matches(a,b,sx,sy):
        if a.get("kind") != b.get("kind"):
            return False
        ai, bi = _interval(a.get("y_interval_mm"),"奥行"), _interval(b.get("y_interval_mm"),"奥行")
        yi = ai if sy == 1 else [-ai[1],-ai[0]]
        if any(abs(v-w)>TOL for v,w in zip(yi,bi)):
            return False
        if a["kind"] == "prism":
            ap,bp = _polygon(a),_polygon(b)
            return len(ap)==len(bp) and all(any(math.dist([sx*x,z],q)<TOL for q in bp) for x,z in ap)
        if a["kind"] == "arc_support":
            return (a.get("side")*sx == b.get("side")
                    and abs(a.get("pivot_x_mm")*sx-b.get("pivot_x_mm"))<TOL
                    and all(abs(a.get(k,0)-b.get(k,0))<TOL for k in ("radius_mm","thickness_mm","alpha_rad","z_offset_mm")))
        return False
    return all(any(matches(a,b,sx,sy) for b in leaves) for a in leaves for sx,sy in ((-1,1),(1,-1)))


def _analyze(project):
    yoke, frames = _outer(project)
    g = yoke["geometry"]
    leaves = _flatten(g)
    if not _symmetric_leaves(leaves):
        raise YokeFitError("ヨークの左右・前後対称を実形状から確認できません。")
    if g.get("kind") == "prism":
        p = _polygon(g)
        if len(p) not in (6, 8):
            raise YokeFitError("この単体ヨークの中央面と支持形状を一意に識別できません。")
        if any(not any(math.dist([-x, z], q) < TOL for q in p) for x, z in p):
            raise YokeFitError("ヨークが左右対称ではありません。")
        top = max(z for _, z in p)
        roof = [(a, b) for a, b in zip(p, p[1:]+p[:1])
                if abs(a[1]-top) < TOL and abs(b[1]-top) < TOL and min(a[0], b[0]) < 0 < max(a[0], b[0])]
        if len(roof) != 1:
            raise YokeFitError("元の中央上面を識別できません。")
        central_half = max(abs(v[0]) for v in roof[0])
        old_half, bottom = max(abs(x) for x, _ in p), min(z for _, z in p)
        edge_z = [z for x, z in p if abs(abs(x)-old_half) < TOL]
        base_top = max(edge_z)
        if base_top >= top-TOL or bottom >= base_top-TOL:
            raise YokeFitError("ヨークの基底と中央上面を識別できません。")
        family = "solid_prism"
        extension = max(0., old_half-max(abs(x) for f in frames.values() for x, _ in f["bottom"]))
    else:
        names = {p.get("name"): p for p in leaves}
        generated = "_fit_base" in names and "_fit_central" in names
        central = names.get("_fit_central" if generated else "central")
        if central is None:
            raise YokeFitError("保存形状の中央板を識別できません。")
        central_half, central_bottom, top = _rectangle(central)
        arcs = [p for p in leaves if p.get("kind") == "arc_support"]
        if arcs and generated:
            base = names["_fit_base"]
            old_half, bottom, base_top = _rectangle(base)
            base_y = _interval(base.get("y_interval_mm"),"基板奥行")
            if any(abs(v-w)>TOL for v,w in zip(base_y,_interval(central.get("y_interval_mm"),"中央板奥行"))):
                raise YokeFitError("円弧ヨークの基板と中央板の奥行が一致しません。")
            if abs(central_bottom-base_top) > TOL or central_half > old_half+TOL or top <= base_top:
                raise YokeFitError("円弧基板と中央板の接続が不正です。")
            expected = {"_fit_base", "_fit_central"} | {f"{bid}_fit_support" for bid in frames}
            if set(names) != expected or len(names) != len(leaves) or len(arcs) != len(frames):
                raise YokeFitError("未知の円弧ヨーク部品を自動追従できません。")
            for bid, frame in frames.items():
                arc = names[f"{bid}_fit_support"]
                r,t,alpha = (_number(arc.get(k), k) for k in ("radius_mm","thickness_mm","alpha_rad"))
                side = 1 if frame["anchor_xz"][0]>0 else -1
                actual = sorted(([side*x,z] for x,z in frame["bottom"]),key=lambda q:q[0])
                if not r>0 or not t>0 or not -math.pi/2<alpha<math.pi/2 or t-r*max(0.,math.sin(alpha))<=0:
                    raise YokeFitError("円弧支持の半径・残厚・角度が不正です。")
                if (arc.get("side") != side or abs(arc.get("pivot_x_mm",math.inf)-side*central_half)>TOL
                        or abs(arc.get("z_offset_mm",0)-top)>TOL or abs(t-(top-bottom))>TOL
                        or math.dist(actual[0],[central_half,top])>TOL
                        or math.dist(actual[1],[central_half+r*math.cos(alpha),top-r*math.sin(alpha)])>TOL):
                    raise YokeFitError("円弧半径・回転軸・支持面と現在の磁石が一致しません。")
                yi = _interval(arc.get("y_interval_mm"),"円弧奥行")
                if yi[0]>frame["y_interval"][0]+TOL or yi[1]<frame["y_interval"][1]-TOL:
                    raise YokeFitError("円弧の奥行が磁石を支持していません。")
                if yi[0]<base_y[0]-TOL or yi[1]>base_y[1]+TOL:
                    raise YokeFitError("円弧支持の奥行が連続した中央板から外れています。")
                outer_base = central_half+math.sqrt(max(0.,r*r-t*t))
                if old_half>outer_base+TOL or base_top>top-r*max(0.,math.sin(alpha))+TOL:
                    raise YokeFitError("基板が円弧外周または磁石支持面の上へ張り出しています。")
            family,extension = "fitted_circular",0.
        elif arcs:
            if len(arcs) != 2 or len(leaves) != 3 or {a.get("side") for a in arcs} != {-1, 1}:
                raise YokeFitError("この円弧ヨーク構成には対応していません。")
            for a in arcs:
                radius = _number(a.get("radius_mm"), "円弧半径")
                thick = _number(a.get("thickness_mm"), "円弧厚み")
                angle = _number(a.get("alpha_rad"), "円弧角度")
                offset = _number(a.get("z_offset_mm", 0), "円弧Z")
                if not 0 < thick < radius or not -math.pi/2 < angle < math.asin(thick/radius):
                    raise YokeFitError("円弧支持の寸法が不正です。")
                if abs(a.get("pivot_x_mm", math.inf)-a["side"]*central_half) > TOL or abs(offset-top) > TOL or abs(offset-thick-central_bottom) > TOL:
                    raise YokeFitError("円弧支持と中央板の接続を確認できません。")
                if _interval(a.get("y_interval_mm"), "円弧奥行") != _interval(central["y_interval_mm"], "中央奥行"):
                    raise YokeFitError("円弧支持の奥行が中央板と一致しません。")
            bottom = central_bottom
            # This is a construction level, not a claimed residual certificate.
            requested = _number(project.get("constraints", {}).get("minimum_yoke_mm", 0), "必要残厚")
            base_top = bottom+max(requested, 1e-6)
            family, extension = "arc_support_union", 0.
        else:
            base = names.get("_fit_base" if generated else "base")
            if base is None:
                raise YokeFitError("前後スリットを残す基板を識別できません。")
            old_half, bottom, base_top = _rectangle(base)
            if abs(central_bottom-base_top) > TOL or central_half > old_half+TOL or top <= base_top:
                raise YokeFitError("基板と中央板の接続が不正です。")
            expected = {"_fit_base", "_fit_central"} if generated else {"base", "central"}
            expected |= {f"{bid}_fit_support" if generated else f"{bid}_support" for bid in frames}
            if set(names) != expected or len(names) != len(leaves):
                raise YokeFitError("未知のヨーク部品・切欠きは自動追従で変更できません。")
            supports = [p for p in leaves if p is not central and p is not base]
            for support in supports:
                pts = _polygon(support)
                if min(z for _, z in pts) < base_top-TOL:
                    raise YokeFitError("支持部と基板の構造を識別できません。")
            if generated:
                extension = max(0., old_half-max(abs(x) for part in supports for x, _ in part["vertices_mm"]))
                family = "fitted_prismatic"
            else:
                extension = max(0., old_half-max(abs(x) for f in frames.values() for x, _ in f["bottom"]))
                family = "slotted_prism_union"
    if not all(math.isfinite(v) for v in (central_half, top, base_top, bottom, extension)):
        raise YokeFitError("ヨーク寸法が非有限です。")
    return dict(yoke=yoke, frames=frames, family=family, central_half=central_half,
                top=top, bottom=bottom, base_top=base_top, extension=extension)


def support_pivots(project):
    """Inner-bottom Y-axis pivots at the actual central top boundaries (XZ)."""
    a = _analyze(project)
    return {bid:[(1 if f["anchor_xz"][0]>0 else -1)*a["central_half"],a["top"]]
            for bid,f in a["frames"].items()}


def describe_yoke_support(project):
    """Return unsupported honestly; fixed-mode outer edits remain available."""
    try:
        a = _analyze(project)
        settings = normalize_yoke_settings(project.get("outer_yoke"))
        circular = settings.get("profile")=="circular"
        result = dict(available=True, profile=a["family"], yoke_id=a["yoke"]["id"],
                      current_thickness_mm=a["top"]-a["bottom"],
                      follow_profile=CIRCULAR_PROFILE if circular else PROFILE,
                      description=("中央上面を保ち、支持根元を中心・磁石幅を半径とする円弧外周で追従します。" if circular else
                                   "中央上面を保ち、直線側面の支持部と連続基板で外側寸法へ追従します。"))
        if a["family"] in ("fitted_prismatic","fitted_circular"):
            leaves = _flatten(a["yoke"]["geometry"])
            points = []
            for g in leaves:
                if g["kind"] == "prism":
                    points.extend(_polygon(g))
                else:
                    x,z,r,t,alpha,side = g["pivot_x_mm"],g.get("z_offset_mm",0),g["radius_mm"],g["thickness_mm"],g["alpha_rad"],g["side"]
                    points.extend([[x,z],[x+side*r*math.cos(alpha),z-r*math.sin(alpha)],[x,z-min(t,r)]])
                    if alpha < 0:
                        points.append([x+side*r,z])
            ys = [v for g in leaves for v in _interval(g["y_interval_mm"], "奥行")]
            remaining = remaining_yoke_thickness(project)
            minimum = _number(project.get("constraints", {}).get("minimum_yoke_mm"), "最低ヨーク残厚")
            required = minimum+(settings["extra_thickness_mm"] if settings["mode"] == "follow" else 0.)
            if remaining is None or minimum <= 0 or not math.isfinite(required):
                raise YokeFitError("現在の形状と設定からヨーク寸法・必要残厚を確認できません。")
            result["summary"] = dict(
                width_mm=max(v[0] for v in points)-min(v[0] for v in points),
                depth_mm=max(ys)-min(ys),
                height_mm=max(v[1] for v in points)-min(v[1] for v in points),
                remaining_yoke_mm=remaining, required_remaining_mm=required,
                thickness_mm=a["top"]-a["bottom"],
                thickness_mode=settings.get("thickness_mode","auto"),
                profile=CIRCULAR_PROFILE if a["family"]=="fitted_circular" else PROFILE,
                method="support_endpoint_to_base_plane" if a["family"]=="fitted_circular" else "polygon_union_vertical_thickness",
                changed=False)
        return result
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return dict(available=False, reason=str(exc))


def _prism(name, p, interval):
    # Remove coincident neighbours when a support meets the base at a vertex.
    points = []
    for q in p:
        if not points or math.dist(q, points[-1]) > 1e-10:
            points.append(list(q))
    if len(points) > 1 and math.dist(points[0], points[-1]) <= 1e-10:
        points.pop()
    return dict(name=name, kind="prism", vertices_mm=points, y_interval_mm=list(interval))


def fit_yoke(base, candidate, settings, *, pivot_mode="center", angle_envelopes=None):
    """Return a new candidate. Contact/collision/domain CAD checks remain mandatory."""
    if not isinstance(settings, dict) or settings.get("mode") != "follow":
        raise YokeFitError("ヨーク追従設定が不正です。")
    try:
        settings = normalize_yoke_settings(settings)
    except OuterMagnetError as exc:
        raise YokeFitError(str(exc)) from exc
    specified = settings.get("thickness_mode","auto")=="specified"
    profile = settings.get("profile","straight")
    if profile not in ("straight","circular") or pivot_mode not in ("center","inner_bottom"):
        raise YokeFitError("ヨーク外周または回転軸の方式が不正です。")
    margins = {k: _number(settings[k], k) for k in ("support_margin_mm", "depth_margin_mm", "extra_thickness_mm")}
    if any(v < 0 for v in margins.values()):
        raise YokeFitError("ヨークの余白・追加残厚は0以上にしてください。")
    if profile=="circular" and margins["support_margin_mm"] != 0:
        raise YokeFitError("円弧半径を磁石幅に一致させるには支持面の余裕を0にしてください。")
    a = _analyze(base)
    yoke, frames = _outer(candidate)
    if yoke["id"] != a["yoke"]["id"] or set(frames) != set(a["frames"]):
        raise YokeFitError("外側磁石・支持ヨークの対象が変更されています。")
    before = {b["id"]: b for b in base["bodies"]}
    if set(before) != {b["id"] for b in candidate["bodies"]}:
        raise YokeFitError("ヨーク追従中に部品の追加・削除はできません。")
    for b in candidate["bodies"]:
        if b["id"] not in frames and b != before[b["id"]]:
            raise YokeFitError("ヨーク追従候補には外側寸法以外の変更を混在できません。")
        if b["id"] in frames:
            old, new = a["frames"][b["id"]], frames[b["id"]]
            if pivot_mode=="center":
                if {k: v for k, v in b.items() if k != "geometry"} != {k: v for k, v in before[b["id"]].items() if k != "geometry"}:
                    raise YokeFitError("外側磁石の磁化・物性は追従で変更できません。")
                if math.dist(old["anchor_xz"], new["anchor_xz"]) > TOL or math.dist(old["u"], new["u"]) > 1e-9:
                    raise YokeFitError("支持面中心・傾きが変更されています。")
            else:
                # The explicit rotation API owns fixed/optimized angle bindings.
                # Permit that metadata and rigid Br rotation, never material or
                # magnetic strength changes in a geometric yoke operation.
                bm,om = b.get("magnetization",{}),before[b["id"]].get("magnetization",{})
                if (any(b.get(k)!=before[b["id"]].get(k) for k in ("material_id","source_magnet"))
                        or any(bm.get(k)!=om.get(k) for k in ("mu_r","material_id"))
                        or abs(math.hypot(*bm["Br_T"])-math.hypot(*om["Br_T"]))>1e-11
                        or abs(bm["Br_T"][1]-om["Br_T"][1])>1e-11):
                    raise YokeFitError("支持軸の回転で磁化強度・物性は変更できません。")
                side = 1 if new["anchor_xz"][0]>0 else -1
                inner = min(new["bottom"],key=lambda v:side*v[0])
                if math.dist(inner,[side*a["central_half"],a["top"]])>TOL:
                    raise YokeFitError("磁石の内側底辺が中央板上面の回転軸と一致しません。")
            if abs(old["y_center"]-new["y_center"])>TOL:
                raise YokeFitError("奥行中心は保持してください。")
    for key in ("constraints", "roi", "materials", "objective", "numerics", "contacts", "design_variables", "array_recipe"):
        if key=="design_variables" and pivot_mode=="inner_bottom":
            continue
        if base.get(key) != candidate.get(key):
            raise YokeFitError("追従中に内側配列・物理条件・制約を変更できません。")
    if angle_envelopes is None:
        angle_envelopes = {}
    if (not isinstance(angle_envelopes,dict) or not set(angle_envelopes)<=set(frames)
            or (angle_envelopes and pivot_mode!="inner_bottom")):
        raise YokeFitError("角度範囲の対象または回転軸が不正です。")
    minimum = _number(candidate.get("constraints", {}).get("minimum_yoke_mm"), "最低ヨーク残厚")
    required = minimum+margins["extra_thickness_mm"]
    if minimum <= 0 or not math.isfinite(required):
        raise YokeFitError("最低ヨーク残厚は正の有限値が必要です。")
    records = []
    for bid, f in frames.items():
        side = 1 if f["anchor_xz"][0] > 0 else -1
        points = sorted(([side*x, z] for x, z in f["bottom"]), key=lambda q: q[0])
        inner, outer = points
        length = math.dist(inner, outer)
        u = [(outer[k]-inner[k])/length for k in (0, 1)]
        angle = math.atan2(-u[1],u[0])
        if not -math.pi/2<angle<math.pi/2:
            raise YokeFitError("支持角度は-90度より大きく90度未満にしてください。")
        maximum = angle
        if bid in angle_envelopes:
            values = angle_envelopes[bid]
            if not isinstance(values,(list,tuple)) or len(values)!=2:
                raise YokeFitError("角度範囲は下限・上限の2成分が必要です。")
            lo,hi = [_number(v,"角度範囲") for v in values]
            if not -90<lo<=math.degrees(angle)+1e-8 or not math.degrees(angle)-1e-8<=hi<90 or lo>hi:
                raise YokeFitError("現在角を含む-90度より大きく90度未満の角度範囲が必要です。")
            maximum = math.radians(hi)
        if profile=="circular" and math.dist(inner,[a["central_half"],a["top"]])>TOL:
            raise YokeFitError("円弧支持には中央板上面と磁石内側底辺の回転軸一致が必要です。")
        # sin(alpha) is monotone on (-pi/2,pi/2). For inward tilt the
        # inner pivot is lower than the outer end, and controls the residual.
        worst_z = a["top"]-(length+margins["support_margin_mm"])*max(0.,math.sin(maximum))
        if pivot_mode=="center":
            inner = [inner[k]-margins["support_margin_mm"]*u[k] for k in (0, 1)]
        outer = [outer[k]+margins["support_margin_mm"]*u[k] for k in (0, 1)]
        if inner[0] <= TOL or u[0] <= 0:
            raise YokeFitError("支持幅が左右中央面を越えるか、支持斜面が対応する向きではありません。")
        start = min(inner[0], a["central_half"])
        zstart = inner[1]+(start-inner[0])*u[1]/u[0]
        if pivot_mode=="center":
            worst_z = min(zstart,outer[1])
        yi = [f["y_interval"][0]-margins["depth_margin_mm"], f["y_interval"][1]+margins["depth_margin_mm"]]
        records.append(dict(id=bid, side=side, start=start, end=outer[0], zstart=zstart, zend=outer[1], y=yi,
                            radius=length,alpha=angle,maximum=maximum,worst_z=worst_z))
    # A slit is an intentional empty interval above the base. Never merge it
    # merely because a new depth or margin requests a larger support.
    has_slots = False
    for side in (-1, 1):
        same = sorted((r for r in records if r["side"] == side), key=lambda r: r["y"][0])
        has_slots |= len(same)>1
        for left, right in zip(same, same[1:]):
            if left["y"][1] >= right["y"][0]-TOL:
                raise YokeFitError("奥行または余白が前後のスリットを閉じます。区間を分離した寸法にしてください。")
    depth = [min(r["y"][0] for r in records), max(r["y"][1] for r in records)]
    base_top = min(a["base_top"], min(min(r["zstart"],r["zend"],r["worst_z"]) for r in records))
    if specified:
        # The requested depth is authoritative, including when it makes the
        # current yoke thinner. A failed residual check must never change it.
        bottom = a["top"]-settings["thickness_mm"]
        if min(r["worst_z"]-bottom for r in records)<required-TOL:
            raise YokeFitError("指定したヨーク厚みでは、現在角または最適化角度範囲の必要残厚を満たせません。厚みまたは角度範囲を変更してください。")
        if has_slots:
            if base_top-bottom<required-TOL:
                raise YokeFitError("指定したヨーク厚みでは、前後スリット底面を保った連続基板の必要残厚を確保できません。")
        else:
            # A single axial interval has no exposed slit floor. Its internal
            # decomposition plane can move when explicitly making it thinner.
            ceiling=min(a["top"],min(min(r["zstart"],r["zend"],r["worst_z"]) for r in records))
            base_top=min(ceiling,max(bottom+required,(bottom+ceiling)/2))
            if base_top>=a["top"]-1e-10:
                base_top=(bottom+a["top"])/2
    elif profile=="circular":
        bottom = min(a["bottom"],min(r["worst_z"] for r in records)-required)
    else:
        bottom = min(a["bottom"], base_top-required)
    if profile=="circular":
        thickness = a["top"]-bottom
        half = a["central_half"]+min(math.sqrt(max(0.,r["radius"]**2-thickness**2)) for r in records)
    else:
        half = max(a["central_half"], max(r["end"] for r in records)+a["extension"])
    if (not all(math.isfinite(v) for v in [half, base_top, bottom, *depth])
            or a["top"] <= base_top+1e-10 or base_top<=bottom+1e-10):
        raise YokeFitError("生成ヨークの寸法が退化または非有限です。")
    central_half = a["central_half"]
    parts = [_prism("_fit_base", [[-half,bottom],[half,bottom],[half,base_top],[-half,base_top]], depth),
             _prism("_fit_central", [[-central_half,base_top],[central_half,base_top],[central_half,a["top"]],[-central_half,a["top"]]], depth)]
    for r in sorted(records, key=lambda r: r["id"]):
        if profile=="circular":
            parts.append(dict(name=r["id"]+"_fit_support",kind="arc_support",side=r["side"],
                pivot_x_mm=r["side"]*central_half,z_offset_mm=a["top"],radius_mm=r["radius"],
                thickness_mm=thickness,alpha_rad=r["alpha"],y_interval_mm=r["y"]))
            continue
        p = [[r["start"],base_top],[r["end"],base_top],[r["end"],r["zend"]],[r["start"],r["zstart"]]]
        p = [[r["side"]*x,z] for x,z in p]
        if r["side"] < 0:
            p.reverse()
        part = _prism(r["id"]+"_fit_support", p, r["y"])
        _polygon(part)
        parts.append(part)
    result = copy.deepcopy(candidate)
    target = next(b for b in result["bodies"] if b["id"] == yoke["id"])
    target["geometry"] = dict(kind="union", name=yoke["geometry"].get("name", yoke["id"]), parts=parts, y_interval_mm=depth)
    remaining = remaining_yoke_thickness(result)
    if remaining is None or remaining < required-TOL:
        raise YokeFitError("生成形状から必要なヨーク残厚を確認できません。")
    warnings = (["ヨーク厚みは中央上面から共通基板下面までの指定値です。必要残厚を満たせない場合は適用を拒否し、自動的に厚くしません。"]
                if specified else ["必要残厚は最低残厚＋追加残厚の下限です。既存の基板下面は必要時のみ下げます。"])
    if profile=="circular":
        warnings.append("円弧は支持根元を中心とし、半径は磁石の支持幅です。残厚は支持面の低い端（内側根元または外端）から共通基板下面までの距離であり、円弧縁の局所最小厚みではありません。")
        warnings.append("基板は円弧底端より内側に収めます。円弧によって前後スリットの底面が中央側へ後退する場合があります。")
    else:
        warnings.append("追従ヨークは直線側面の支持部・中央板・連続基板で構成します。中央上面と前後スリットを保ち、支持幅と奥行を合わせます。")
    if profile=="straight" and a["family"] in ("arc_support_union","fitted_circular"):
        warnings.append("元の円弧支持の角丸外周は、追従形状では直線側面へ変更されます。")
    if angle_envelopes:
        warnings.append("指定角度範囲の残厚下限を解析的に確保しています。全範囲の磁石間干渉・ROI隙間の保証は別途必要です。")
    range_remaining = min(r["worst_z"]-bottom for r in records)
    if profile=="straight":
        range_remaining=min(range_remaining,remaining)
    elif has_slots and specified:
        range_remaining=min(range_remaining,base_top-bottom)
    if range_remaining<required-TOL:
        raise YokeFitError("生成ヨークは指定角度範囲の必要残厚を満たしません。指定厚みを自動変更せず候補を拒否します。")
    outer_extent = max(a["central_half"]+r["radius"] if profile=="circular" and r["alpha"]<0 else r["end"] for r in records)
    return dict(project=result, summary=dict(width_mm=2*max(half,outer_extent), depth_mm=depth[1]-depth[0],
                height_mm=max(a["top"], max(max(r["zstart"],r["zend"]) for r in records))-bottom,
                remaining_yoke_mm=remaining, required_remaining_mm=required,
                thickness_mm=a["top"]-bottom,
                thickness_mode=settings.get("thickness_mode","auto"),
                profile=CIRCULAR_PROFILE if profile=="circular" else PROFILE,
                method="support_endpoint_to_base_plane" if profile=="circular" else "polygon_union_vertical_thickness",
                range_remaining_yoke_mm=range_remaining,
                angle_range_status="residual_only" if angle_envelopes else "current_angle_only",
                changed=target["geometry"] != yoke["geometry"], warnings=warnings))


def _edges(p):
    return [(a, b) for a, b in zip(p, p[1:]+p[:1]) if abs(b[0]-a[0]) > 1e-12]


def _height(edge, x):
    a, b = edge
    return a[1]+(x-a[0])*(b[1]-a[1])/(b[0]-a[0])


def remaining_yoke_thickness(project):
    """Geometry-derived residual using the active profile's stated convention.

    Circular supports use the lower support-endpoint-to-common-base-plane
    definition (inner root for inward tilt), not the local thickness of a
    circular edge (which tapers to 0).
    Prisms partition every Y interval and every X vertex/edge crossing. Within each
    resulting slab the union's top and bottom are linear, so endpoint extrema
    give the exact minimum. Multiple vertical components/unknown forms return
    None; no historical metadata or claimed certificate is consulted.
    """
    try:
        yokes = [b for b in project["bodies"] if b.get("role") == "yoke"]
        if len(yokes) != 1:
            return None
        leaves = _flatten(yokes[0]["geometry"])
        if any(g.get("kind")=="arc_support" for g in leaves):
            a = _analyze(project)
            if a["family"]!="fitted_circular":
                return None
            return min(g.get("z_offset_mm",0)-g["radius_mm"]*max(0.,math.sin(g["alpha_rad"]))-a["bottom"]
                       for g in leaves if g["kind"]=="arc_support")
        polygons = [(_polygon(g), _interval(g.get("y_interval_mm"), "奥行")) for g in leaves]
        yevents = sorted({y for _, yi in polygons for y in yi})
        minimum = math.inf
        for ya, yb in zip(yevents, yevents[1:]):
            ym = (ya+yb)/2
            active = [p for p, yi in polygons if yi[0] < ym < yi[1]]
            if not active:
                return None
            edges = [e for p in active for e in _edges(p)]
            events = {v[0] for p in active for v in p}
            for i, e in enumerate(edges):
                a, b = e
                slope = (b[1]-a[1])/(b[0]-a[0])
                intercept = a[1]-slope*a[0]
                for f in edges[i+1:]:
                    c, d = f
                    other = (d[1]-c[1])/(d[0]-c[0])
                    if abs(slope-other) < 1e-14:
                        continue
                    x = (c[1]-other*c[0]-intercept)/(slope-other)
                    if max(min(a[0],b[0]),min(c[0],d[0])) < x < min(max(a[0],b[0]),max(c[0],d[0])):
                        events.add(x)
            events = sorted(events)
            for xa, xb in zip(events, events[1:]):
                if xb-xa < 1e-10:
                    continue
                xm = (xa+xb)/2
                sections = []
                for p in active:
                    crossing = sorted((e for e in _edges(p) if min(e[0][0],e[1][0]) < xm < max(e[0][0],e[1][0])), key=lambda e: _height(e,xm))
                    if len(crossing) % 2:
                        return None
                    sections.extend((crossing[i],crossing[i+1]) for i in range(0,len(crossing),2))
                if not sections:
                    return None
                sections.sort(key=lambda pair: _height(pair[0],xm))
                lower, upper = sections[0]
                for lo, hi in sections[1:]:
                    if _height(lo,xm) > _height(upper,xm)+TOL:
                        return None
                    if _height(hi,xm) > _height(upper,xm):
                        upper = hi
                minimum = min(minimum, *(_height(upper,x)-_height(lower,x) for x in (xa,xb)))
        return max(0., minimum) if math.isfinite(minimum) else None
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, ZeroDivisionError):
        return None
