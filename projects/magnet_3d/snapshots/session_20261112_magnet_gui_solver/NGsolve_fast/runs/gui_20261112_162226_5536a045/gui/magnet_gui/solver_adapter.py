"""Exact GUI-to-FEM snapshots and candidate regeneration.

Importing this module never imports NGSolve, generates a mesh, or starts a solve.
Only ``build_mesh`` is a numerical preparation operation; the job worker must
perform the current candidate's CAD/constraint checks before calling it.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re

from .schema import project_digest, validate_project


class AdapterError(ValueError):
    pass


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _valid(project):
    errors = validate_project(project)
    if errors:
        raise AdapterError("計算条件が不正です: " + " / ".join(errors[:6]))


def active_variables(project):
    """Inner fixed flags and explicit outer modes determine the optimizer vector.

The old stage-2 ``optimization_enabled=False`` on inner variables was a solver
availability flag. It is not a request to fix all inner angles.
"""
    _valid(project)
    bodies = {b["id"]: b for b in project["bodies"]}
    outer = {"outer_angle_"+g["id"]: g["angle"] for g in project.get("outer_layout", {}).get("groups", [])}
    seen, out = set(), []
    contact_ids = {c[k] for c in project.get("contacts", []) for k in ("a", "b")}
    for variable in project["design_variables"]:
        v = copy.deepcopy(variable)
        ids = v["body_ids"]
        if not ids or len(ids) != len(set(ids)) or seen.intersection(ids):
            raise AdapterError("設計変数の部品所属が空、重複、または複数の角度群に重複しています。")
        seen.update(ids)
        if any(bodies[bid]["role"] != "magnet" for bid in ids):
            raise AdapterError("設計変数は永久磁石だけを参照する必要があります。")
        if v["id"] in outer:
            active = outer[v["id"]]["mode"] == "optimize"
            v["motion"] = "outer_support_and_yoke"
        else:
            fixed = [bool(bodies[bid].get("fixed")) or bodies[bid]["magnetization"]["mode"] == "fixed" for bid in ids]
            if not v.get("fixed", False) and any(fixed) and not all(fixed):
                raise AdapterError("共有角度群に固定磁石と可動磁石が混在しています。")
            active = not v.get("fixed", False) and not all(fixed) and v["min_deg"] < v["max_deg"]
            v["motion"] = "legacy_supported_rotation" if any(bid in contact_ids for bid in ids) else "inner_rotation"
        if active:
            v.update(initial_rad=math.radians(v["value_deg"]),
                     bounds_rad=[math.radians(v["min_deg"]), math.radians(v["max_deg"])])
            out.append(v)
    return out


def _numerics(project):
    n = copy.deepcopy(project.get("numerics", {}))
    for key in ("order", "scale"):
        if key not in n:
            raise AdapterError(f"計算精度 {key} が未指定です。")
    n["extent_mm"] = n.get("extent_mm", n.get("extent"))
    if not isinstance(n["order"], int) or isinstance(n["order"], bool) or not 1 <= n["order"] <= 8:
        raise AdapterError("有限要素次数は1〜8の整数で指定してください。")
    for key in ("scale", "extent_mm"):
        if not _finite(n.get(key)) or n[key] <= 0:
            raise AdapterError(f"{key} は正の有限数で指定してください。")
    # Straight-sided D05 had no high-order geometry. The modern curved cases
    # explicitly store curve_order=7 and retain it unchanged.
    n.setdefault("curve_order", 1)
    if not isinstance(n["curve_order"], int) or isinstance(n["curve_order"], bool) or not 1 <= n["curve_order"] <= 10:
        raise AdapterError("曲面次数が不正です。")
    accuracy = n.setdefault("numerical_accuracy", {})
    if accuracy.get("Newton_relative", 1e-12) != 1e-12:
        raise AdapterError("このGPU実装はNewton相対残差1e-12を使用します。異なる精度は未対応です。")
    accuracy.setdefault("Newton_relative", 1e-12)
    return n


def export_case(project):
    """Export current bodies and physics, never a source run's case generator."""
    _valid(project)
    variables = active_variables(project)
    numerics = _numerics(project)
    formulation = project.get("metadata", {}).get("formulation")
    if formulation != "3D_H1_scalar_potential_full_domain":
        raise AdapterError("対応する定式化は全領域3D H1スカラーポテンシャル法です。")
    yokes = [b for b in project["bodies"] if b["role"] == "yoke"]
    magnets = [b for b in project["bodies"] if b["role"] == "magnet"]
    if len(yokes) != 1 or not magnets or len(yokes)+len(magnets) != len(project["bodies"]):
        raise AdapterError("1個の連結ヨークと永久磁石の構成が必要です。")
    material = next((m for m in project["materials"] if m["id"] == yokes[0]["material_id"]), {})
    source = material.get("source", {})
    if not isinstance(source, dict):
        raise AdapterError("ヨーク材料則の定義が不正です。")
    known_law = (source.get("selected") == "ma2015" and source.get("tail") == "vacuum_c1"
                 and source.get("tail_transition_T") == .05)
    known_law |= source.get("steel") == "unchanged nonlinear ma2015/vacuum_c1"
    if material.get("id") != "steel_ma2015" or material.get("kind") != "yoke" or not known_law:
        raise AdapterError("対応するヨーク材料は既存ma2015 / vacuum_c1（遷移0.05 T）です。材料則を置換しません。")
    murs = {b["magnetization"]["mu_r"] for b in magnets}
    if len(murs) != 1:
        raise AdapterError("現在のGPU組立は磁石の共通比透磁率を必要とします。異なる値を混在できません。")
    if any(not re.fullmatch(r"[A-Za-z0-9_-]+", b["id"]) or b["id"] == "steel" for b in magnets):
        raise AdapterError("FEM材料名に使う磁石IDは英数字・_・-で、steel以外にしてください。")
    objective = copy.deepcopy(project["objective"])
    roi = project["roi"]
    if roi.get("field_quantity") != "|B|":
        raise AdapterError("目的関数の磁場量は |B| に対応しています。")
    if roi["shape"] == "ellipsoid":
        if objective.get("type") != "normalized_residual_plus_gradient_penalty":
            raise AdapterError("体積ROIの目的関数が未対応です。")
        if not _finite(objective.get("gradient_weight")) or objective["gradient_weight"] < 0 or not _finite(objective.get("gradient_reference_T_m")) or objective["gradient_reference_T_m"] <= 0:
            raise AdapterError("勾配目的関数の係数が不正です。")
        quadrature = copy.deepcopy(roi.get("source", {}).get("volume_quadrature"))
        if not isinstance(quadrature, list) or len(quadrature) != 3 or any(not isinstance(x, int) or isinstance(x, bool) or x < 2 for x in quadrature):
            raise AdapterError("体積ROIの保存済み積分次数が必要です。")
    elif roi["shape"] == "ellipse":
        if objective.get("type") != "affine_residual_plus_weighted_slope" or not _finite(objective.get("slope_weight")) or objective["slope_weight"] < 0:
            raise AdapterError("面積ROIの目的関数が未対応です。")
        quadrature = copy.deepcopy(roi.get("source", {}).get("quadrature"))
        if not isinstance(quadrature, dict) or any(not isinstance(quadrature.get(k), int) or isinstance(quadrature.get(k), bool) or quadrature[k] < 2 for k in ("radial_squared_Gauss", "azimuth_uniform")):
            raise AdapterError("面積ROIの保存済み積分次数が必要です。")
    else:
        raise AdapterError("未対応のROI形状です。")
    solids, magnetic = [], {}
    material_names = {b["id"]: ("steel" if b["role"] == "yoke" else b["id"]) for b in project["bodies"]}
    for body in project["bodies"]:
        g = copy.deepcopy(body["geometry"])
        g["name"] = material_names[body["id"]]
        solids.append(g)
        if body["role"] == "magnet":
            magnetic[body["id"]] = dict(Br_xyz_T=copy.deepcopy(body["magnetization"]["Br_T"]),
                                       mur=body["magnetization"]["mu_r"], material=body["material_id"],
                                       fixed=bool(body.get("fixed")), mode=body["magnetization"]["mode"])
    from .geometry import body_bounds
    bounds = [body_bounds(b) for b in project["bodies"]]
    cfg = dict(formulation=formulation, mur=next(iter(murs)), layout=dict(solids=solids), magnets=magnetic,
               depth_mm=max(b[1][1] for b in bounds)-min(b[0][1] for b in bounds),
               physical_magnet_count=len(magnetic), active_magnet_count=len(magnetic),
               ROI=dict(shape=roi["shape"], full_dimensions_xyz_mm=copy.deepcopy(roi["full_dimensions_mm"]),
                        center_xyz_mm=copy.deepcopy(roi["center_mm"]), center_mm=[roi["center_mm"][0], roi["center_mm"][2]],
                        **({"volume_quadrature": quadrature} if roi["shape"] == "ellipsoid" else {"quadrature": quadrature})),
               objective=objective, constraints=copy.deepcopy(project["constraints"]),
               gui_project_hash=project_digest(project), gui_material_names=material_names,
               gui_materials=copy.deepcopy(project["materials"]), gui_design_variables=copy.deepcopy(project["design_variables"]),
               design_variables=[v["initial_rad"] for v in variables], variable_names=[v["id"] for v in variables],
               variable_units=["rad"]*len(variables), gui_numerics=copy.deepcopy(project["numerics"]))
    unsupported = [v["id"] for v in variables if v["motion"] == "legacy_supported_rotation"]
    diagnostics = dict(gradient_method="selectable_adjoint_or_finite_difference", all_angle_collision_certified=False,
                       current_candidate_CAD_required=True, optimization_supported=not unsupported,
                       unsupported_variables=unsupported,
                       warning="随伴法または比較用の有限差分法を選択できます。各候補のCAD検査を行い、外側角度全域の干渉安全性は保証しません。")
    return dict(cfg=cfg, project_hash=cfg["gui_project_hash"], numerics=numerics, variables=variables,
                initial_rad=[v["initial_rad"] for v in variables], bounds_rad=[v["bounds_rad"] for v in variables], diagnostics=diagnostics)


def candidate_project(project, q_rad):
    """Regenerate a design from a fixed base snapshot; do not accumulate edits."""
    variables = active_variables(project)
    if not isinstance(q_rad, (list, tuple)):
        try:
            q_rad = list(q_rad)
        except TypeError as exc:
            raise AdapterError("角度ベクトルが不正です。") from exc
    if len(q_rad) != len(variables) or not all(_finite(x) for x in q_rad):
        raise AdapterError("設計角度の個数または数値が不正です。")
    targets = {}
    for v, value in zip(variables, q_rad):
        lo, hi = v["bounds_rad"]
        if not lo-1e-12 <= value <= hi+1e-12:
            raise AdapterError(f"{v['id']}: 角度が探索範囲外です。")
        if float(value) != v["initial_rad"]:
            if v["motion"] == "legacy_supported_rotation":
                raise AdapterError("旧方式の支持磁石角度は外側磁石編集で内側底辺軸へ移行してから最適化してください。")
            targets[v["id"]] = math.degrees(float(value))
    p = copy.deepcopy(project)
    if not targets:
        return p
    recipe = p.get("array_recipe")
    managed = set()
    if recipe:
        recipe = copy.deepcopy(recipe)
        for group in recipe["angle_groups"]:
            managed.add(group["id"])
            if group["id"] in targets:
                group["value_deg"] = targets[group["id"]]
        if managed.intersection(targets):
            from .array_recipe import generate_array
            p = generate_array(p, recipe)["project"]
    outer = {"outer_angle_"+g["id"]: g["id"] for g in p.get("outer_layout", {}).get("groups", [])}
    if set(outer).intersection(targets):
        from .outer_magnets import describe_outer_magnets, resize_outer_magnets
        recipe = describe_outer_magnets(p)["recipe"]
        for group in recipe["groups"]:
            vid = "outer_angle_"+group["id"]
            if vid in targets:
                group["angle"]["initial_deg"] = targets[vid]
        p = resize_outer_magnets(p, recipe)["project"]
    for vid in targets.keys()-managed-set(outer):
        from .geometry import edit_project
        p = edit_project(p, dict(type="set_group_angle", group_id=vid, angle_deg=targets[vid]))
    # Array regeneration retains unmanaged variables first; restore the base
    # vector order so result labels and subsequent optimizer coordinates agree.
    by_id = {v["id"]: v for v in p["design_variables"]}
    if set(by_id) != {v["id"] for v in project["design_variables"]}:
        raise AdapterError("角度候補の生成で設計変数の所属が変わりました。")
    p["design_variables"] = [by_id[v["id"]] for v in project["design_variables"]]
    _valid(p)
    return p


def geometry_key(project):
    """Fields change with Br even when a mesh can be reused; this key is mesh only."""
    data = {k: project[k] for k in ("roi", "numerics")}
    data["bodies"] = [{"id": b["id"], "role": b["role"], "geometry": b["geometry"]} for b in project["bodies"]]
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def roi_points(cfg, resolution=None):
    """Original physical-area/volume quadratures at the edited ROI coordinates."""
    import numpy as np
    roi = cfg["ROI"]
    c = np.asarray(roi["center_xyz_mm"], dtype=float)
    axes = np.asarray(roi["full_dimensions_xyz_mm"], dtype=float)/2
    if roi["shape"] == "ellipse":
        q = roi["quadrature"]
        nr, na = resolution or (q["radial_squared_Gauss"], q["azimuth_uniform"])
        t, w = np.polynomial.legendre.leggauss(nr)
        r = np.sqrt((t+1)/2)[:, None]
        a = 2*np.pi*np.arange(na)[None, :]/na
        points = np.column_stack([(axes[0]*r*np.cos(a)).ravel(), np.zeros(nr*na), (axes[2]*r*np.sin(a)).ravel()])+c
        weights = np.broadcast_to((w/2/na)[:, None], (nr, na)).ravel().copy()
        return points, weights
    if roi["shape"] != "ellipsoid":
        raise AdapterError("未対応のROI形状です。")
    n, m, k = resolution or roi["volume_quadrature"]
    r, wr = np.polynomial.legendre.leggauss(n)
    r, wr = (r+1)/2, wr/2
    u, wu = np.polynomial.legendre.leggauss(m)
    a = 2*np.pi*np.arange(k)/k
    rr, uu, aa = np.meshgrid(r, u, a, indexing="ij")
    points = np.column_stack([(rr*np.sqrt(1-uu*uu)*np.cos(aa)).ravel(),
                              (rr*np.sqrt(1-uu*uu)*np.sin(aa)).ravel(), (rr*uu).ravel()])*axes+c
    weights = np.broadcast_to((wr*r*r)[:, None, None]*wu[None, :, None]*2*np.pi/k,
                              (n, m, k)).ravel().copy()*np.prod(axes)
    return points, weights


def analyze_roi(B, weights, points_mm, objective):
    """Same saved objectives; no conversion between area and volume formulas."""
    import numpy as np
    B, w = np.asarray(B, dtype=float), np.asarray(weights, dtype=float)
    if not np.isfinite(B).all() or not np.isfinite(w).all() or not (w >= 0).all() or w.sum() <= 0:
        raise AdapterError("ROIの磁場値または積分重みが不正です。")
    w = w/w.sum()
    points = np.asarray(points_mm, dtype=float)
    p = points*.001
    p = p-w@p
    area = objective["type"] == "affine_residual_plus_weighted_slope"
    if area:
        p = p[:, [0, 2]]
    magnitude = np.linalg.norm(B, axis=1)
    mean = float(w@magnitude)
    if not mean > 0 or magnitude.min() <= 0:
        raise AdapterError("ゼロ磁場では規格化目的関数を定義できません。")
    covariance = p.T@(w[:, None]*p)
    g = np.linalg.solve(covariance, p.T@(w*(magnitude-mean if area else magnitude)))
    slope = p@g
    residual = magnitude-mean-slope
    vr, vs = float(w@(residual*residual)), float(w@(slope*slope))
    vt = float(w@((magnitude-mean)**2))
    if abs(vr+vs-vt) >= 1e-14:
        raise AdapterError("ROIの分散分解が成立しません。")
    if area:
        J = (vr+objective["slope_weight"]*vs)/mean**2
        out = dict(J=J, weighted_RMS_ppm=math.sqrt(J)*1e6, gx_T_m=float(g[0]), gz_T_m=float(g[1]),
                   slope_weight=objective["slope_weight"], ROI_definition="Uniform physical area ellipse at configured coordinates")
    else:
        D = vr/mean**2
        G = float(g@g)/objective["gradient_reference_T_m"]**2
        J = D+objective["gradient_weight"]*G
        out = dict(J=J, objective_score_ppm=math.sqrt(J)*1e6,
                   objective_score_note="sqrt(composite dimensionless J)*1e6; not magnetic-field RMS",
                   residual_variance_normalized=D, gradient_penalty_unweighted=G,
                   gradient_penalty_weighted=objective["gradient_weight"]*G,
                   gradient_weight=objective["gradient_weight"], gradient_reference_T_m=objective["gradient_reference_T_m"],
                   gradient_soft_target_only=True, gx_T_m=float(g[0]), gy_T_m=float(g[1]), gz_T_m=float(g[2]),
                   gradient_norm_T_m=float(np.linalg.norm(g)), ROI_definition="Uniform volume ellipsoid",
                   ROI_full_dimensions_xyz_mm=(2*np.sqrt(5*np.diag(covariance))*1000).tolist())
    out.update(mean_mT=mean*1000, ROI_center_xyz_mm=(w@points).tolist(), mean_floor_T=objective.get("mean_floor_T"))
    for name, variance in (("residual", vr), ("slope", vs), ("total", vt)):
        out[name+"_RMS_ppm"] = math.sqrt(variance)/mean*1e6
        out[name+"_RMS_mT"] = math.sqrt(variance)*1000
    return out


def build_mesh(project, cfg=None, emit=None):
    """Mesh exact GUI CAD in metres using source mesh sizes and adaptive regions.

This function does not certify constraints. The worker must reject an unchecked
candidate before entry. Source fixed ROI/near boxes are expanded where needed;
element sizes, order, extent, grading and curvature settings are retained.
"""
    import time
    import ngsolve as ng
    import netgen.occ as occ
    from .geometry import _occ_solid, body_bounds
    exported = export_case(project)
    if cfg is not None and cfg != exported["cfg"]:
        raise AdapterError("メッシュ対象とFEM設定のスナップショットが一致しません。")
    cfg = exported["cfg"]
    n = exported["numerics"]
    emit = emit or (lambda *args, **kwargs: None)
    start = time.perf_counter()
    extent, scale = n["extent_mm"], n["scale"]
    def box(bounds):
        return occ.Box(occ.Pnt(*(v*.001 for v in bounds[0])), occ.Pnt(*(v*.001 for v in bounds[1])))
    solids, expected = [], {}
    for body in project["bodies"]:
        name = cfg["gui_material_names"][body["id"]]
        obj = _occ_solid(body["geometry"], occ).Scale(occ.Pnt(0, 0, 0), .001)
        expected[name] = obj.mass
        obj.mat(name)
        obj.faces.name = "interface"
        obj.maxh = (3. if name == "steel" else 2.4)*scale*.001
        g = body["geometry"]
        if g["kind"] == "prism":
            vertices = g["vertices_mm"]
            width = min(math.hypot(a[0]-b[0], a[1]-b[1]) for a, b in zip(vertices, vertices[1:]+vertices[:1]))
        elif g["kind"] == "cylinder":
            width = 2*g["radius_mm"]
        else:
            width = math.inf
        narrow = width < 4.3
        obj.faces.maxh = (1. if narrow and name != "steel" else 2.)*scale*.001
        solids.append(obj)
    combined = solids[0]
    for obj in solids[1:]:
        combined = combined+obj
    bounds = [body_bounds(b) for b in project["bodies"]]
    c, d = project["roi"]["center_mm"], project["roi"]["full_dimensions_mm"]
    # Keep the established refinement boxes at the source dimensions. Expand
    # them for resized or moved geometry; never clip material out of the mesh.
    roi_bounds = [[c[k]-max(d[k]/2+(.5 if k != 2 else 1.), .5) for k in range(3)],
                  [c[k]+max(d[k]/2+(.5 if k != 2 else 1.), .5) for k in range(3)]]
    column_bounds = [[min(-11., roi_bounds[0][0]), min(-10., roi_bounds[0][1]), min(24., roi_bounds[0][2])],
                     [max(11., roi_bounds[1][0]), max(10., roi_bounds[1][1]), max(c[2]+18., roi_bounds[1][2])]]
    near_bounds = [[min((-65.,-45.,-20.)[k], min(b[0][k] for b in bounds)-5., column_bounds[0][k]-2.) for k in range(3)],
                   [max((65.,45.,65.)[k], max(b[1][k] for b in bounds)+5., column_bounds[1][k]+2.) for k in range(3)]]
    if any(near_bounds[0][k] <= -extent or near_bounds[1][k] >= extent for k in range(3)):
        raise AdapterError("外部境界内に必要な細分化領域が収まりません。解析領域を確認してください。")
    outer = box([[-extent]*3, [extent]*3]); outer.faces.name = "outer"
    near, column, roi = [box(b) for b in (near_bounds, column_bounds, roi_bounds)]
    axis = box([[c[0]-1, c[1]-1, column_bounds[0][2]], [c[0]+1, c[1]+1, column_bounds[1][2]]])
    axis = axis*column
    regions = [("air_far", outer-near, extent/3), ("air_near", near-column, 6.),
               ("air_column", (column-roi)-axis, 2.), ("air_roi", roi-axis, .9), ("air_axis", axis, .55)]
    air = []
    for name, region, h in regions:
        region = region-combined
        if region.mass <= 1e-20:
            continue
        region.mat(name); region.maxh = h*scale*.001
        air.append(region)
    geo = occ.OCCGeometry(occ.Glue(air+solids))
    emit("mesh_generation", geometry_s=time.perf_counter()-start)
    mesh = ng.Mesh(geo.GenerateMesh(maxh=extent*.001/3, grading=.35, curvaturesafety=2.))
    mesh.Curve(n["curve_order"])
    volumes = {name: float(ng.Integrate(1, mesh, definedon=mesh.Materials(name), order=22)) for name in mesh.GetMaterials()}
    errors = {name: abs(volumes.get(name, 0.)/volume-1) for name, volume in expected.items()}
    total_error = abs(sum(volumes.values())/(2*extent*.001)**3-1)
    if max(errors.values()) >= 1e-7 or total_error >= 1e-7:
        raise AdapterError("メッシュの材料体積または全領域体積の保存検査に失敗しました。")
    return mesh, dict(expected_volumes_m3=expected, measured_volumes_m3=volumes,
                      maximum_relative_volume_error=max(errors.values()), total_domain_volume_relative_error=total_error,
                      extent_mm=extent, scale=scale, curve_order=n["curve_order"], elements=mesh.ne,
                      geometry_key=geometry_key(project), mesh_preparation_s=time.perf_counter()-start,
                      refinement_regions_mm=dict(near=near_bounds, column=column_bounds, roi=roi_bounds),
                      constraint_checks="worker must verify current candidate separately")
