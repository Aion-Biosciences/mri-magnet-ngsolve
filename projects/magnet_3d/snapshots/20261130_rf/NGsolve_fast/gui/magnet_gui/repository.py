"""Read-only adapters for saved NGSolve design and result evidence.

No solver imports, no meshes generated, no executable source loaded.  Sources
are restricted to registered workspace runs and explicitly known artifact paths.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import json
import math
from pathlib import Path
import re
from urllib.parse import quote

from .schema import SCHEMA_VERSION, UNITS, validate_project, project_digest

CURATED = [
    ("opt_3mm6seg_raise_addlower_depth70_roi40_gpu_20261108_v1", "98磁石・27角度 / ROI z=40 mm"),
    ("opt_3mm6seg_raise_addlower_depth70_roi36_gpu_20261107_v1", "98磁石・27角度 / ROI z=36 mm"),
    ("opt_cylinder16_shift2_outer6_slit_yoke14_roi36_deer_20261105_v1", "円柱16本＋外側6個 / スリットヨーク"),
    ("d05_reference", "D05 基準 / 20磁石・面積ROI"),
]
STATE_LABELS = {"initial_p4": "初期 p4", "selected_p4": "採用 p4", "independent_p5": "独立検証 p5", "final": "採用結果"}
MAP_LABELS = {
    "full_field_flux.png": "中央断面 |B|・投影磁束線",
    "ROI_uniformity_sections.png": "ROI断面の磁場分布",
    "center_axis_field_gradient.png": "Z軸 磁場・局所勾配",
    "geometry_3d.png": "保存された3D形状",
    "magnetization_sections.png": "断面配置と磁化方向",
    "yoke_arc_detail.png": "円弧ヨークと接触",
    "yoke_slit_detail.png": "ヨークスリット詳細",
    "final_3D_depth60_mean28_Bmap.png": "D05 中央断面 磁場分布",
    "final_axis_and_ROI_height.png": "D05 Z軸・ROI高さ走査",
}


def _finite_json(value):
    """Saved diagnostics can contain NaN; expose these as missing, never zero."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(k): _finite_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite_json(v) for v in value]
    return value


def _read(path, default=None):
    if not path.is_file():
        return default
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("設定ファイルが読込上限を超えています。")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _geometry(raw, depth):
    g = copy.deepcopy(raw)
    g.setdefault("kind", "prism")
    g.setdefault("y_interval_mm", [-depth / 2, depth / 2])
    if g["kind"] == "union":
        g["parts"] = [_geometry(p, depth) for p in g["parts"]]
    return g


class Repository:
    def __init__(self, root, project_directory=None):
        self.root = Path(root).resolve()
        from .result_bundle import BundleStore
        self.bundles = BundleStore(self.root, project_directory)
        self._catalog = None

    def _within(self, path):
        path = Path(path).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("ワークスペース外のファイルは読み込めません。")
        return path

    def _run(self, case_id):
        if not isinstance(case_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", case_id):
            raise ValueError("ケースIDが不正です。")
        if case_id == "d05_reference":
            return self._within(self.root / "reference")
        if case_id.startswith('bundle_'):
            return self.bundles.mount(case_id)
        path = self._within(self.root / "runs" / case_id)
        if not path.is_dir():
            raise ValueError("指定したケースが見つかりません。")
        if case_id.startswith('rf_') or (path/'rf_job.json').exists():
            raise ValueError('RF準備ジョブは静磁場の計算結果ではありません。')
        return path

    def _case_path(self, case_id):
        run = self._run(case_id)
        if case_id == "d05_reference":
            return self._within(run / "final/final_config.json")
        summary = _read(self._within(run / "output/FINAL_SUMMARY.json"), {})
        best = _read(self._within(run / "best_feasible.json"), {})
        selected = summary.get("selected", best.get("label"))
        paths = []
        if isinstance(selected, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", selected):
            paths.append(run / "results" / selected / "case3d.json")
        paths.extend([run / "results/final_p5/case3d.json", run / "output/final_config.json", run / "config/case3d.json"])
        for p in paths:
            if self._within(p).is_file():
                c = _read(p)
                if isinstance(c, dict) and isinstance(c.get("layout", {}).get("solids"), list) and c.get("magnets") and c.get("ROI"):
                    return p.resolve()
        raise ValueError("このケースには対応する保存済み形状設定がありません。")

    def list_cases(self, include_jobs=True):
        # Rebuild so newly completed GUI jobs appear without a server restart.
        candidates = list(CURATED)
        seen = {i for i, _ in candidates}
        runs = self.root / "runs"
        if runs.is_dir():
            for p in sorted(runs.iterdir(), key=lambda p: p.name, reverse=True):
                if p.name.startswith('rf_') or (p/'rf_job.json').exists():
                    continue
                if p.is_dir() and p.name not in seen and (p / "config/case3d.json").is_file():
                    candidates.append((p.name, p.name.removeprefix("opt_")))
        rows = []
        for cid, label in candidates:
            try:
                if cid.startswith('gui_'):
                    from . import job_results
                    run = self._run(cid)
                    if include_jobs and job_results.completed(run):
                        p = job_results.project(run, self.root)
                        if not p.get('metadata', {}).get('synthetic_validation'):
                            rows.append(dict(id=cid, label='計算結果 / '+p['name'], magnet_count=sum(b['role']=='magnet' for b in p['bodies']), variable_count=len(p['design_variables']), roi=p['roi'], has_results=True, curated=False))
                    continue
                case = _read(self._case_path(cid))
                # Earlier segmented families have different angle conventions
                # (and source-specific gradient definitions).  Do not advertise
                # them as editable until an explicit adapter is provided.
                if not any(key in case for key in ("design_variables", "angles10_rad")):
                    continue
                roi = self._roi(case["ROI"])
                output = self._run(cid) / "output"
                rows.append(dict(id=cid, label=label, magnet_count=len(case["magnets"]),
                                 variable_count=len(case.get("design_variables", case.get("angles10_rad", []))),
                                 roi=roi, has_results=(output / "FINAL_SUMMARY.json").is_file() or (output / "final_metrics.json").is_file(),
                                 curated=cid in {i for i,_ in CURATED}))
            except (ValueError, TypeError, KeyError, OSError):
                continue
        self._catalog = rows
        return copy.deepcopy(rows)

    @staticmethod
    def _roi(raw):
        raw = copy.deepcopy(raw)
        center = raw.get("center_xyz_mm", raw.get("center_mm", [0, 0, 0]))
        if len(center) == 2:
            center = [center[0], 0.0, center[1]]
        dims = raw.get("full_dimensions_xyz_mm")
        if dims is None:
            dims = [raw.get("width_mm", 15.0), 0.0, raw.get("thickness_mm", 3.0)]
        return dict(shape=raw["shape"], center_mm=center, full_dimensions_mm=dims,
                    weighting=raw.get("weighting", "uniform volume"), source=raw,
                    purpose="optimization", field_quantity="|B|")

    def load_case(self, case_id):
        run = self._run(case_id)
        if case_id.startswith(('gui_', 'bundle_')):
            from .job_results import project
            return project(run, self.root)
        path = self._case_path(case_id)
        cfg = _read(path)
        exp = _read(self._within(run / "config/experiment.json"), {})
        is_d05 = case_id == "d05_reference" or "angles10_rad" in cfg
        if case_id == "d05_reference":
            exp = _read(self._within(self.root / "template/config/experiment.json"), {})
        depth = float(cfg.get("depth_mm", 60))
        q = cfg.get("design_variables", cfg.get("angles10_rad", cfg.get("angle_rad", [])))
        names = cfg.get("variable_names", [f"角度 {i+1}" for i in range(len(q))])
        bounds = exp.get("bounds", [[-math.pi, math.pi] for _ in q])
        if len(bounds) != len(q):
            bounds = [[-math.pi, math.pi] for _ in q]
        if is_d05:
            initial = exp.get("initial_x_rad")
            if not isinstance(initial, list) or len(initial) != 10:
                raise ValueError("D05の元の初期角と探索範囲を確認できません。")
            bounds = [[v-math.pi, v+math.pi] for v in initial]
            if len(bounds) == 10:
                bounds[-1] = [math.radians(7), math.asin(.45)]
            names = [f"内側左右ペア {i+1}" for i in range(9)] + ["外側左右ペア"]
        groups = {}
        if is_d05:
            original = _read(self._within(self.root / "template/config/case.json"), {})
            for j, pair in enumerate(original.get("symmetry", {}).get("pairs", [])):
                groups[f"mag_inner_{pair['left_index_0based']}"] = (j, -1)
                groups[f"mag_inner_{pair['right_index_0based']}"] = (j, 1)
            groups.update(mag_left=(9, 1), mag_right=(9, -1))
        bodies = []
        materials = {}
        for raw in cfg["layout"]["solids"]:
            bid = raw["name"]
            m = cfg["magnets"].get(bid)
            role = "magnet" if m is not None else "yoke"
            geom = _geometry(raw, depth)
            mode = "fixed"
            index = None
            sign = 1
            if m is not None:
                kind = m.get("optimization_kind", "shape_and_magnetization")
                mode = "fixed" if m.get("fixed") else "magnetization" if "magnetization_angle_only" in kind else "coupled"
                index = m.get("inner_variable", m.get("outer_variable", m.get("group")))
                sign = m.get("rotation_sign", m.get("z_sign", 1))
                if is_d05:
                    index, sign = groups.get(bid, (None, 1))
            group = f"angle_{index}" if index is not None and 0 <= int(index) < len(q) else None
            angle = geom.get("actual_angle_rad", float(q[index])*sign if group else m.get("theta_rad", 0) if m else 0)
            material_id = m.get("material", "saved_permanent_magnet") if m else "steel_ma2015"
            mag = dict(Br_T=copy.deepcopy(m.get("Br_xyz_T", [0,0,0])) if m else [0,0,0],
                       material_id=material_id, mu_r=m.get("mur", cfg.get("mur", 1.05)) if m else 1.0, mode=mode)
            bodies.append(dict(id=bid, name=bid, role=role, geometry=geom, magnetization=mag,
                               fixed=bool(m.get("fixed", False)) if m else True, visible=True,
                               group_id=group, rotation_sign=sign, angle_rad=angle,
                               source_magnet=copy.deepcopy(m), material_id=material_id))
            materials.setdefault(material_id, dict(id=material_id, name=material_id, kind=role,
                                                  mu_r=mag["mu_r"] if m else None,
                                                  source=copy.deepcopy(cfg.get("steel", cfg.get("material_assumptions", {}))) if not m else {"material":m.get("material"), "source":"saved case"}))
        variables = []
        for j, value in enumerate(q):
            lo, hi = bounds[j]
            if value < lo-1e-8 or value > hi+1e-8:
                raise ValueError(f"保存角度 {j+1} が元の探索範囲と一致しません。専用アダプタが必要です。")
            variables.append(dict(id=f"angle_{j}", name=names[j] if j < len(names) else f"角度 {j+1}",
                                  value_deg=math.degrees(value), min_deg=math.degrees(lo), max_deg=math.degrees(hi),
                                  body_ids=[b["id"] for b in bodies if b["group_id"] == f"angle_{j}"],
                                  fixed=False, kind="angle", optimization_enabled=False,
                                  capability="editing_only_stage_2"))
        objective = copy.deepcopy(cfg.get("objective", {}))
        if not objective:
            objective = {k:copy.deepcopy(v) for k,v in cfg["ROI"].items() if k in ("objective_type", "slope_weight", "optimize_equivalent_objective", "field_quantity")}
        objective.setdefault("type", "affine_residual_plus_weighted_slope" if is_d05 else "normalized_residual_plus_gradient_penalty")
        con = copy.deepcopy(cfg.get("constraints", {}))
        floor = con.get("mean_floor_T", objective.get("mean_floor_T", cfg.get("mean_floor_T", exp.get("mean_floor_T"))))
        if floor is None:
            raise ValueError("保存ケースの平均磁場下限制約を確認できません。")
        con.update(minimum_gap_mm=con.get("noncontact_gap_min_mm", cfg.get("geometry_guard", {}).get("minimum_noncontact_gap_mm", .5)),
                   minimum_yoke_mm=con.get("yoke_remaining_thickness_min_mm", 3.0),
                   mean_floor_T=floor)
        steel_id = next((b["id"] for b in bodies if b["role"] == "yoke"), None)
        contacts = [dict(a=steel_id, b=b["id"], kind="contact", type="contact", tolerance_mm=1e-6,
                         source="saved_model_outer_yoke_support") for b in bodies
                    if steel_id and (b["id"].startswith("outer") or is_d05 and b["id"] in ("mag_left", "mag_right"))]
        labels = dict(CURATED)
        project = dict(schema_version=SCHEMA_VERSION, id=case_id, name=labels.get(case_id, case_id), revision=0,
                       units=copy.deepcopy(UNITS), source=dict(run_id=case_id, case_path=path.relative_to(self.root).as_posix(),
                                                            hash=_sha(path), selection="saved_selected" if "/results/" in path.as_posix() or is_d05 else "saved_configuration"),
                       bodies=bodies, roi=self._roi(cfg["ROI"]), objective=objective, constraints=con,
                       contacts=contacts, design_variables=variables, materials=list(materials.values()),
                       numerics={k:copy.deepcopy(exp[k]) for k in ("order", "curve_order", "extent_mm", "extent", "scale", "numerical_accuracy", "worker_threads", "BLAS_threads", "linear_backend", "setup_backend") if k in exp},
                       validation={"state":"source_evidence", "current_geometry_checked":False, "optimization_available":False},
                       metadata=dict(source_snapshot=copy.deepcopy(cfg), geometry_contract=copy.deepcopy(cfg.get("geometry_contract", cfg.get("geometry_guard", {}))),
                                     experiment_snapshot=copy.deepcopy(exp), formulation=cfg.get("formulation"),
                                     source_is_read_only=True, coordinate_convention="X 横 / Y 奥行 / Z 高さ; mm",
                                     stage="viewer_and_geometry_editor", numerical_solves=0))
        errors = validate_project(project)
        if errors:
            raise ValueError("保存ケースを共通設定に変換できません: " + "; ".join(errors[:8]))
        project["source"]["project_hash"] = project_digest(project)
        return project

    def _asset_map(self, case_id):
        output = self._run(case_id) / "output"
        names = list(MAP_LABELS) + ["center_axis.csv", "final_axis.csv", "metrics.csv", "angles.csv", "magnetization.csv"]
        return {n:self._within(output/n) for n in names if self._within(output/n).is_file()}

    def asset_path(self, case_id, asset_id):
        paths = self._asset_map(case_id)
        if asset_id not in paths:
            raise ValueError("公開されていない成果物です。")
        return paths[asset_id]

    def fields(self, case_id):
        from .field_data import list_fields
        if case_id.startswith(('gui_', 'bundle_')):
            self.load_case(case_id)  # Includes explicitly opened validation jobs.
        elif case_id not in {case["id"] for case in self.list_cases()}:
            raise FileNotFoundError("登録されていないケースです。")
        return list_fields(self.root, self._run(case_id), case_id)

    def field(self, case_id, field_id):
        from .field_data import load_field
        from .field_sections import saved_magnet_sections, unavailable
        if case_id.startswith(('gui_', 'bundle_')):
            self.load_case(case_id)
        elif case_id not in {case["id"] for case in self.list_cases()}:
            raise FileNotFoundError("登録されていないケースです。")
        if field_id not in ("full_xz", "roi_xz", "roi_yz", "roi_xy"):
            raise FileNotFoundError("登録されていない磁場データです。")
        result = load_field(self.root, self._run(case_id), case_id, field_id)
        try:
            # Only the immutable saved case is eligible. The browser's edited
            # project is never accepted by this read-only field endpoint.
            result["outlines"] = saved_magnet_sections(self.load_case(case_id), result)
        except Exception as exc:
            # Optional geometry annotations must not hide otherwise readable B.
            result["outlines"] = unavailable("保存時の磁石断面を読み込めません: " + str(exc))
        return result

    def _axis(self, case_id):
        assets = self._asset_map(case_id)
        path = assets.get("center_axis.csv", assets.get("final_axis.csv"))
        if not path:
            return None
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            columns = list(reader.fieldnames or [])
            values = {c:[] for c in columns}
            for row in reader:
                for c in columns:
                    try:
                        v = float(row[c])
                        values[c].append(v if math.isfinite(v) else None)
                    except (TypeError, ValueError):
                        values[c].append(None)
        aliases = {
            "Bx_T": ("p5_Bx_T", "p4_Bx_T", "Bx_mT"),
            "By_T": ("p5_By_T", "p4_By_T", "By_mT"),
            "Bz_T": ("p5_Bz_T", "p4_Bz_T", "Bz_mT"),
            "magnitude_T": ("p5_magnitude_T", "p4_magnitude_T", "Bnorm_mT"),
            "gradient_T_m": ("p5_direct_gradient_T_m", "p4_direct_gradient_T_m", "dBnorm_dz_h010_T_m"),
        }
        alias_sources = {}
        for new, choices in aliases.items():
            for old in choices:
                if old in values:
                    values[new] = [v * .001 if v is not None and old.endswith("mT") else v for v in values[old]]
                    alias_sources[new] = old
                    break
        columns = list(values)
        count = len(values.get("z_mm", []))
        return dict(x_key="z_mm", columns=columns, series=values,
                    rows=[[values[c][i] for c in columns] for i in range(count)], count=count,
                    source=path.relative_to(self.root).as_posix(), hash=_sha(path), alias_sources=alias_sources,
                    line=dict(x_mm=0,y_mm=0), units=dict(z_mm="mm", Bx_T="T", By_T="T", Bz_T="T", magnitude_T="T", gradient_T_m="T/m"),
                    canonical_state="independent_p5" if "p5_magnitude_T" in values else "selected_p4" if "p4_magnitude_T" in values else "saved_final_p5",
                    canonical_label="独立検証 p5" if "p5_magnitude_T" in values else "採用 p4" if "p4_magnitude_T" in values else "保存された最終 p5",
                    gradient_definition="保存された軸上局所微分。ROI一次fit勾配とは異なります。")

    def results(self, case_id):
        run = self._run(case_id)
        if case_id.startswith(('gui_', 'bundle_')):
            from .job_results import results
            data = results(run, self.root)
            if case_id.startswith('bundle_'):
                path = self.bundles.find(case_id)
                data['saved_result'].update(path=str(path), bytes=path.stat().st_size)
            return data
        project = self.load_case(case_id)
        case_path = self._within(self.root / project["source"]["case_path"])
        result_path = self._within(case_path.parent / "result.json")
        # The FEM status must belong to the exact selected geometry being shown,
        # never to whichever unrelated best/complete flag happens to be present.
        selected_result = _read(result_path, {})
        selected_geometry = _read(self._within(case_path.parent / "geometry_checks.json"), {})
        output = run / "output"
        summary = _read(self._within(output / "FINAL_SUMMARY.json"), {})
        completion = _read(self._within(run / "completion.json"), {})
        states = []
        metrics = {}
        for key in ("initial_p4", "selected_p4", "independent_p5"):
            if isinstance(summary.get(key), dict):
                states.append(dict(id=key, label=STATE_LABELS[key], metrics=summary[key]))
        if states:
            metrics = summary.get("selected_p4", states[-1]["metrics"])
        else:
            metrics = _read(self._within(output / "final_metrics.json"), {})
            if metrics:
                states.append(dict(id="final", label="採用結果", metrics=metrics))
        optimization = summary.get("optimization", _read(self._within(run / "optimization_summary.json"), {}))
        residual = selected_result.get("nonlinear_relative_residual")
        result_complete = selected_result.get("complete") is True
        if case_id == "d05_reference":
            residual = metrics.get("nonlinear_residual")
            result_complete = isinstance(residual, (float, int))
        fem = "converged" if result_complete and isinstance(residual,(float,int)) and residual < 1e-12 else "unknown"
        source = copy.deepcopy(project["source"])
        if selected_result:
            source.update(field_result_path=result_path.relative_to(self.root).as_posix(), field_result_hash=_sha(result_path))
            source["selected_metrics_match"] = all(
                k in metrics and math.isclose(metrics[k], selected_result.get("metrics", {}).get(k, float("nan")), rel_tol=1e-10, abs_tol=1e-12)
                for k in ("J", "mean_mT"))
            if not source["selected_metrics_match"]:
                # Preserve the raw summary states for evidence but display the
                # metrics belonging to the actually imported field as primary.
                metrics = selected_result.get("metrics", {})
                source["metrics_note"] = "集計表と選択場の指標が異なるため、選択場の保存値を表示しています。"
        export_record = _read(self._within(output / "evaluation.json"), {})
        source["matched_export_hashes"] = {}
        for file_path in (case_path, result_path):
            if file_path.is_file() and file_path.is_relative_to(run):
                relative = file_path.relative_to(run).as_posix()
                expected = export_record.get("source_sha256", {}).get(relative)
                if expected:
                    source["matched_export_hashes"][relative] = _sha(file_path) == expected
        if any(v is False for v in source["matched_export_hashes"].values()):
            source["evidence_warning"] = "保存グラフ生成時の入力ハッシュと現在の入力が一致しません。"
        margins = summary.get("constraint_margins", {})
        constraints = "passed" if margins and all(isinstance(v,(int,float)) and v >= 0 for v in margins.values()) else "unknown"
        if all(k in selected_geometry for k in ("minimum_noncontact_gap_mm", "remaining_yoke_mm", "no_positive_volume_overlap")) and isinstance(metrics.get("mean_mT"), (int,float)):
            measured = [metrics["mean_mT"] - project["constraints"]["mean_floor_T"]*1000,
                        selected_geometry.get("minimum_noncontact_gap_mm", -math.inf)-project["constraints"]["minimum_gap_mm"],
                        selected_geometry.get("remaining_yoke_mm", -math.inf)-project["constraints"]["minimum_yoke_mm"]]
            constraints = "passed" if all(v >= -1e-7 for v in measured) and selected_geometry.get("no_positive_volume_overlap") is True else "failed"
        verified = completion.get("numerical_verification_passed", summary.get("numerical_validation_complete", summary.get("complete_numerical_validation")))
        verification = "passed" if verified is True else "unknown"
        stop = completion.get("stop_reason", optimization.get("stop_reason", optimization.get("message", "unknown")))
        converged = completion.get("optimization_converged", optimization.get("success"))
        optstate = "converged" if converged is True else "iteration_limit" if stop == "iteration_limit" else "not_converged" if converged is False else "unknown"
        if case_id == "d05_reference":
            validation = _read(self._within(run / "final/final_validation.json"), {})
            termination = _read(self._within(run / "final/termination_summary.json"), {})
            phase = termination.get("phase2", {}).get("termination", {})
            optstate = "converged" if phase.get("optimizer_success") else "unknown"
            stop = phase.get("reason", "unknown")
            constraints = "passed" if validation.get("all_mean_constraints_passed") and metrics.get("minimum_gap_mm", -1) >= project["constraints"]["minimum_gap_mm"] else "unknown"
            checks = validation.get("independent_checks", {})
            verification = "recorded" if checks else "unknown"
            summary = dict(validation=validation, optimization=termination)
        maps = []
        for name, path in self._asset_map(case_id).items():
            if name in MAP_LABELS:
                url = f"/api/cases/{quote(case_id)}/assets/{quote(name)}"
                maps.append(dict(id=name, label=MAP_LABELS[name], url=url, image_url=url, kind="image", hash=_sha(path)))
        defs = dict(mean="ROI重み付き平均 |B|", total_RMS="傾斜込みのRMS / 平均 |B| × 10^6",
                    residual_RMS="一次fitの傾斜を除いた残差RMS / 平均 |B| × 10^6",
                    gradient="ROI内の一次fit勾配。軸上局所微分とは別量。",
                    objective="複合目的関数。sqrt(J)×10^6を磁場RMSと同一視しません。",
                    maps="保存計算時の条件による図。編集した設計の再計算結果ではありません。")
        # An optional damaged numerical grid must not hide the independent
        # saved geometry, metrics, axis CSV, or image evidence.
        fields_error = None
        try:
            fields = self.fields(case_id)
        except (ValueError, OSError) as exc:
            fields, fields_error = [], str(exc)
        return _finite_json(dict(case_id=case_id, metrics=metrics, states=states,
                                 status=dict(fem=fem, constraints=constraints, verification=verification,
                                             optimization=optstate, stop_reason=stop, numerical_residual=residual,
                                             global_optimum_certified=False),
                                 roi=project["roi"], objective=project["objective"], source=source,
                                 definitions=defs, axis=self._axis(case_id), maps=maps, fields=fields, fields_error=fields_error,
                                 optimization=optimization, validation=summary.get("validation", {}),
                                 constraint_margins=margins, saved_only=True, new_FEM_solves=0))
