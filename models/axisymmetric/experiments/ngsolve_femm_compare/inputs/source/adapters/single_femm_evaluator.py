"""Single-process FEMM evaluator."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Any

import numpy as np

from femm_pole_opt.adapters.femm_adapter import FemmSession, close_femm_session, open_femm_session
from femm_pole_opt.adapters.femm_geometry_builder import build_femm_geometry_plan, draw_geometry_plan
from femm_pole_opt.core.exceptions import ConfigError
from femm_pole_opt.io_utils import save_json
from femm_pole_opt.paths import artifacts_root, ensure_dir
from femm_pole_opt.specs.execution_spec import ExecutionSpec
from femm_pole_opt.specs.problem_spec import MaterialScenario, MeshPolicy, ProblemSpec, ShapeFamilySpec
from femm_pole_opt.specs.results import EvalRequest, EvalResult


_TIMING_KEYS = ("geometry", "solve", "postprocess", "total")
_STATUS_OK = "ok"
_STATUS_GEOMETRY_ERROR = "geometry_error"
_STATUS_SOLVER_ERROR = "solver_error"
_STATUS_TIMEOUT = "timeout"

# In FEMM magnetics, +90 degrees corresponds to +z in the axisymmetric r-z plane.
_PLUS_Z_MAGNETIZATION_DEG = 90.0
_MATERIAL_PROP_NAME = 0
_MATERIAL_PROP_HC = 3


def _zero_timings() -> dict[str, float]:
    return {key: 0.0 for key in _TIMING_KEYS}


def _sanitize_request_id(request_id: str) -> str:
    sanitized = re.sub(r"[^A-Za-z0-9_.-]+", "_", request_id.strip())
    return sanitized or "eval"


def _remove_file_if_exists(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass


def _empty_result(
    req: EvalRequest,
    *,
    status: str,
    message: str,
    worker_id: int,
    timings_s: dict[str, float] | None = None,
    artifact_paths: dict[str, str] | None = None,
) -> EvalResult:
    return EvalResult(
        request_id=req.request_id,
        status=status,
        message=message,
        center_Bz_T=None,
        center_Br_T=None,
        shell_Bz_T=(),
        shell_Br_T=(),
        num_elements=None,
        timings_s=timings_s or _zero_timings(),
        artifact_paths=artifact_paths or {},
        worker_id=worker_id,
    )


def _result_to_json_dict(result: EvalResult) -> dict[str, Any]:
    return {
        "request_id": result.request_id,
        "status": result.status,
        "message": result.message,
        "center_Bz_T": result.center_Bz_T,
        "center_Br_T": result.center_Br_T,
        "shell_Bz_T": list(result.shell_Bz_T),
        "shell_Br_T": list(result.shell_Br_T),
        "num_elements": result.num_elements,
        "timings_s": dict(result.timings_s),
        "artifact_paths": dict(result.artifact_paths),
        "worker_id": result.worker_id,
    }


@dataclass(frozen=True)
class _TempMagnetMaterial:
    base_name: str
    temp_name: str
    h_c_value: float


@dataclass(frozen=True)
class _ScenarioMaterialPlan:
    problem: ProblemSpec
    temp_magnet_materials: tuple[_TempMagnetMaterial, ...]


class SingleFemmEvaluator:
    """Evaluate one FEMM model solve in the current Python process."""

    def __init__(
        self,
        problem_spec: ProblemSpec,
        execution_spec: ExecutionSpec,
        material_registry: dict[str, str] | None = None,
    ) -> None:
        self.problem = problem_spec
        self.execution = execution_spec
        self.material_registry = material_registry or {}
        self._material_library_entries: dict[str, dict[str, str | float]] | None = None

    def evaluate(self, req: EvalRequest) -> EvalResult:
        validation_error = self._validate_request(req)
        if validation_error is not None:
            return _empty_result(
                req,
                status=_STATUS_GEOMETRY_ERROR,
                message=validation_error,
                worker_id=0,
                timings_s={"geometry": 0.0, "solve": 0.0, "postprocess": 0.0, "total": 0.0},
            )
        if self.problem.boundary.mode == "abc":
            raise NotImplementedError("boundary.mode='abc' is not implemented in Chapter 4.")

        work_context: TemporaryDirectory[str] | None = None
        if req.save_artifacts:
            work_dir = ensure_dir(artifacts_root() / "single_eval" / f"{self._timestamp_prefix()}_{_sanitize_request_id(req.request_id)}")
        else:
            work_context = TemporaryDirectory(prefix="single_eval_", dir=str(artifacts_root()))
            work_dir = Path(work_context.name)

        session: FemmSession | None = None
        try:
            session = open_femm_session(self.execution)
            return self._evaluate_with_open_session(
                req,
                session=session,
                work_dir=work_dir,
                file_basename=_sanitize_request_id(req.request_id),
                worker_id=0,
            )
        finally:
            if session is not None:
                close_femm_session(session)
            if work_context is not None:
                work_context.cleanup()

    def evaluate_many(self, reqs: Sequence[EvalRequest]) -> list[EvalResult]:
        return [self.evaluate(req) for req in reqs]

    def close(self) -> None:
        return None

    def _evaluate_with_open_session(
        self,
        req: EvalRequest,
        *,
        session: FemmSession,
        work_dir: Path,
        file_basename: str,
        worker_id: int,
    ) -> EvalResult:
        start_total = perf_counter()
        timings_s = _zero_timings()
        artifact_paths: dict[str, str] = {}
        base_path = (work_dir / file_basename).resolve()
        fem_path = base_path.with_suffix(".fem")

        validation_error = self._validate_request(req)
        if validation_error is not None:
            timings_s["total"] = perf_counter() - start_total
            return _empty_result(
                req,
                status=_STATUS_GEOMETRY_ERROR,
                message=validation_error,
                worker_id=worker_id,
                timings_s=timings_s,
            )

        if self.problem.boundary.mode == "abc":
            raise NotImplementedError("boundary.mode='abc' is not implemented in Chapter 4.")

        mesh_policy = req.mesh_policy_override or self.problem.mesh_policy_nominal
        shape_family = self._shape_family_for_request(req)
        material_plan = self._build_material_plan(req)
        problem_for_request = material_plan.problem
        femm = session.femm

        try:
            geometry_start = perf_counter()
            plan = build_femm_geometry_plan(
                problem_for_request,
                req.native_coeff_mm,
                mesh_policy=mesh_policy,
                shape_family_override=shape_family,
                magnetization_deg=_PLUS_Z_MAGNETIZATION_DEG,
            )
            timings_s["geometry"] = perf_counter() - geometry_start
        except ValueError as exc:
            timings_s["geometry"] = perf_counter() - geometry_start
            timings_s["total"] = perf_counter() - start_total
            result = _empty_result(
                req,
                status=_STATUS_GEOMETRY_ERROR,
                message=str(exc),
                worker_id=worker_id,
                timings_s=timings_s,
            )
            return self._finalize_result(
                req,
                result=result,
                base_path=base_path,
                artifact_paths=artifact_paths,
            )

        try:
            femm.newdocument(0)
            self._configure_problem(femm, mesh_policy)
            self._load_materials(femm, material_plan)
            femm.mi_defineouterspace(plan.kelvin_zo_mm, plan.kelvin_ro_mm, plan.kelvin_ri_mm)
            draw_geometry_plan(femm, plan)
            femm.mi_saveas(str(fem_path))
            artifact_paths["fem"] = str(fem_path)
        except (ConfigError, NotImplementedError):
            raise
        except Exception as exc:
            timings_s["total"] = perf_counter() - start_total
            result = _empty_result(
                req,
                status=_STATUS_SOLVER_ERROR,
                message=f"FEMM pre-solve setup failed: {exc}",
                worker_id=worker_id,
                timings_s=timings_s,
            )
            return self._finalize_result(
                req,
                result=result,
                base_path=base_path,
                artifact_paths=artifact_paths,
            )

        try:
            solve_start = perf_counter()
            self._analyze(femm)
            femm.mi_loadsolution()
            timings_s["solve"] = perf_counter() - solve_start

            post_start = perf_counter()
            femm.mo_smooth(req.smooth)
            center_Br_T, center_Bz_T = self._sample_point(femm, 0.0, 0.0)
            shell_Br_T, shell_Bz_T = self._sample_shell_points(femm, req)
            num_elements = int(femm.mo_numelements()) if req.return_mesh_stats or req.save_artifacts else int(femm.mo_numelements())
            timings_s["postprocess"] = perf_counter() - post_start
            timings_s["total"] = perf_counter() - start_total

            ans_path = fem_path.with_suffix(".ans")
            if ans_path.exists():
                artifact_paths["ans"] = str(ans_path)

            result = EvalResult(
                request_id=req.request_id,
                status=_STATUS_OK,
                message="",
                center_Bz_T=center_Bz_T,
                center_Br_T=center_Br_T,
                shell_Bz_T=shell_Bz_T,
                shell_Br_T=shell_Br_T,
                num_elements=num_elements,
                timings_s=timings_s,
                artifact_paths=dict(artifact_paths),
                worker_id=worker_id,
            )
            return self._finalize_result(
                req,
                result=result,
                base_path=base_path,
                artifact_paths=artifact_paths,
            )
        except Exception as exc:
            timings_s["total"] = perf_counter() - start_total
            result = _empty_result(
                req,
                status=_STATUS_SOLVER_ERROR,
                message=f"FEMM solve/postprocess failed: {exc}",
                worker_id=worker_id,
                timings_s=timings_s,
            )
            return self._finalize_result(
                req,
                result=result,
                base_path=base_path,
                artifact_paths=artifact_paths,
            )
        finally:
            try:
                femm.mo_close()
            except Exception:
                pass
            try:
                femm.mi_close()
            except Exception:
                pass

    def _validate_request(self, req: EvalRequest) -> str | None:
        sample_r_mm = np.asarray(req.sample_r_mm, dtype=np.float64)
        sample_z_mm = np.asarray(req.sample_z_mm, dtype=np.float64)
        native_coeff_mm = np.asarray(req.native_coeff_mm, dtype=np.float64)

        if sample_r_mm.ndim != 1 or sample_z_mm.ndim != 1:
            return "sample_r_mm and sample_z_mm must be one-dimensional."
        if len(sample_r_mm) != len(sample_z_mm):
            return "sample_r_mm and sample_z_mm must have the same length."
        if native_coeff_mm.ndim != 1:
            return "native_coeff_mm must be one-dimensional."
        if native_coeff_mm.shape[0] != self.problem.shape_family.native_n_ctrl:
            return f"native_coeff_mm must have length {self.problem.shape_family.native_n_ctrl}."
        if not np.all(np.isfinite(sample_r_mm)) or not np.all(np.isfinite(sample_z_mm)):
            return "sample_r_mm and sample_z_mm must contain only finite values."
        if not np.all(np.isfinite(native_coeff_mm)):
            return "native_coeff_mm must contain only finite values."
        if np.any(sample_r_mm < 0.0):
            return "sample_r_mm must be non-negative."
        if req.smooth not in {"on", "off"}:
            return "smooth must be 'on' or 'off'."
        if req.render_u_override is not None:
            render_u = np.asarray(req.render_u_override, dtype=np.float64)
            if render_u.ndim != 1:
                return "render_u_override must be one-dimensional when provided."
            if render_u.shape[0] < 2:
                return "render_u_override must contain at least two points."
            if not np.all(np.isfinite(render_u)):
                return "render_u_override must contain only finite values."
            if np.any(render_u < 0.0) or np.any(render_u > 1.0):
                return "render_u_override values must lie within [0, 1]."
            if np.any(np.diff(render_u) <= 0.0):
                return "render_u_override must be strictly increasing."
        return None

    def _shape_family_for_request(self, req: EvalRequest) -> ShapeFamilySpec:
        if req.render_u_override is None:
            return self.problem.shape_family
        return replace(
            self.problem.shape_family,
            render_u=tuple(float(value) for value in np.asarray(req.render_u_override, dtype=np.float64)),
        )

    def _configure_problem(self, femm: Any, mesh_policy: MeshPolicy) -> None:
        femm.mi_probdef(0, "millimeters", "axi", float(mesh_policy.solver_precision), 0, float(mesh_policy.minangle_deg))
        femm.mi_smartmesh(1 if mesh_policy.smartmesh else 0)

    def _load_materials(self, femm: Any, material_plan: _ScenarioMaterialPlan) -> None:
        for temp_material in material_plan.temp_magnet_materials:
            self._clone_material_with_hc_override(
                femm,
                base_name=temp_material.base_name,
                temp_name=temp_material.temp_name,
                h_c_value=temp_material.h_c_value,
            )

        names = {
            material_plan.problem.materials_nominal.magnet_top.material_name,
            material_plan.problem.materials_nominal.magnet_bottom.material_name,
            material_plan.problem.materials_nominal.pole.material_name,
            material_plan.problem.materials_nominal.air.material_name,
        }
        temp_names = {material.temp_name for material in material_plan.temp_magnet_materials}
        for material_name in sorted(names):
            if material_name in temp_names:
                continue
            try:
                femm.mi_getmaterial(material_name)
            except Exception as exc:
                raise ConfigError(f"Failed to load FEMM material '{material_name}': {exc}") from exc

    def _build_material_plan(self, req: EvalRequest) -> _ScenarioMaterialPlan:
        effective_problem = self._problem_with_registry_overrides()
        scenario = req.material_scenario
        if scenario is None:
            return _ScenarioMaterialPlan(problem=effective_problem, temp_magnet_materials=())

        pole_material_name = self._scenario_pole_material_name(scenario)
        magnet_hc_scale = self._scenario_magnet_hc_scale(scenario)
        magnet_hc_absolute = self._scenario_magnet_hc_absolute(scenario)
        if pole_material_name is None and magnet_hc_scale is None and magnet_hc_absolute is None:
            return _ScenarioMaterialPlan(problem=effective_problem, temp_magnet_materials=())

        materials = effective_problem.materials_nominal
        temp_materials: list[_TempMagnetMaterial] = []
        magnet_top_name = materials.magnet_top.material_name
        magnet_bottom_name = materials.magnet_bottom.material_name
        request_token = _sanitize_request_id(req.request_id)

        if magnet_hc_scale is not None or magnet_hc_absolute is not None:
            top_hc_nominal = self._material_hc_from_library(magnet_top_name)
            bottom_hc_nominal = self._material_hc_from_library(magnet_bottom_name)
            top_hc_value = top_hc_nominal * magnet_hc_scale if magnet_hc_scale is not None else magnet_hc_absolute
            bottom_hc_value = bottom_hc_nominal * magnet_hc_scale if magnet_hc_scale is not None else magnet_hc_absolute
            magnet_top_name = f"{materials.magnet_top.material_name}__{scenario.name}__top__{request_token}"
            magnet_bottom_name = f"{materials.magnet_bottom.material_name}__{scenario.name}__bottom__{request_token}"
            temp_materials.extend(
                (
                    _TempMagnetMaterial(
                        base_name=materials.magnet_top.material_name,
                        temp_name=magnet_top_name,
                        h_c_value=float(top_hc_value),
                    ),
                    _TempMagnetMaterial(
                        base_name=materials.magnet_bottom.material_name,
                        temp_name=magnet_bottom_name,
                        h_c_value=float(bottom_hc_value),
                    ),
                )
            )

        materials_override = replace(
            materials,
            magnet_top=replace(materials.magnet_top, material_name=magnet_top_name),
            magnet_bottom=replace(materials.magnet_bottom, material_name=magnet_bottom_name),
            pole=replace(
                materials.pole,
                material_name=pole_material_name if pole_material_name is not None else materials.pole.material_name,
            ),
        )
        return _ScenarioMaterialPlan(
            problem=replace(effective_problem, materials_nominal=materials_override),
            temp_magnet_materials=tuple(temp_materials),
        )

    def _problem_with_registry_overrides(self) -> ProblemSpec:
        materials = self.problem.materials_nominal
        resolved_materials = replace(
            materials,
            magnet_top=replace(
                materials.magnet_top,
                material_name=self.material_registry.get("magnet_top", materials.magnet_top.material_name),
            ),
            magnet_bottom=replace(
                materials.magnet_bottom,
                material_name=self.material_registry.get("magnet_bottom", materials.magnet_bottom.material_name),
            ),
            pole=replace(
                materials.pole,
                material_name=self.material_registry.get("pole", materials.pole.material_name),
            ),
            air=replace(
                materials.air,
                material_name=self.material_registry.get("air", materials.air.material_name),
            ),
        )
        return replace(self.problem, materials_nominal=resolved_materials)

    def _scenario_pole_material_name(self, scenario: MaterialScenario) -> str | None:
        if scenario.pole_material_name_override:
            return str(scenario.pole_material_name_override)
        override = scenario.pole_overrides.get("material_name")
        if isinstance(override, str) and override.strip():
            return override
        return None

    def _scenario_magnet_hc_scale(self, scenario: MaterialScenario) -> float | None:
        if scenario.magnet_hc_scale is not None:
            value = float(scenario.magnet_hc_scale)
            if not np.isfinite(value) or value <= 0.0:
                raise ConfigError("MaterialScenario.magnet_hc_scale must be a positive finite value.")
            return value
        for key in ("magnet_hc_scale", "hc_scale"):
            if key in scenario.magnet_overrides:
                value = float(scenario.magnet_overrides[key])
                if not np.isfinite(value) or value <= 0.0:
                    raise ConfigError(f"MaterialScenario magnet override {key!r} must be positive and finite.")
                return value
        return None

    def _scenario_magnet_hc_absolute(self, scenario: MaterialScenario) -> float | None:
        for key in ("H_c", "Hc", "h_c"):
            if key in scenario.magnet_overrides:
                value = float(scenario.magnet_overrides[key])
                if not np.isfinite(value) or value <= 0.0:
                    raise ConfigError(f"MaterialScenario magnet override {key!r} must be positive and finite.")
                return value
        return None

    def _clone_material_with_hc_override(
        self,
        femm: Any,
        *,
        base_name: str,
        temp_name: str,
        h_c_value: float,
    ) -> None:
        try:
            femm.mi_getmaterial(base_name)
            femm.mi_modifymaterial(base_name, _MATERIAL_PROP_NAME, temp_name)
            femm.mi_getmaterial(base_name)
            femm.mi_modifymaterial(temp_name, _MATERIAL_PROP_HC, float(h_c_value))
        except Exception as exc:
            raise ConfigError(
                f"Failed to clone FEMM material '{base_name}' as '{temp_name}' with H_c={h_c_value}: {exc}"
            ) from exc

    def _material_hc_from_library(self, material_name: str) -> float:
        entries = self._material_library_entries
        if entries is None:
            entries = self._load_material_library_entries()
            self._material_library_entries = entries
        record = entries.get(material_name)
        if record is None or "H_c" not in record:
            raise ConfigError(f"Material library entry for '{material_name}' does not provide H_c.")
        return float(record["H_c"])

    def _load_material_library_entries(self) -> dict[str, dict[str, str | float]]:
        femm_bin = Path(self.execution.femm_exe_path).resolve().parent
        matlib_path = femm_bin / "matlib.dat"
        if not matlib_path.exists():
            raise ConfigError(f"FEMM material library not found: {matlib_path}")

        entries: dict[str, dict[str, str | float]] = {}
        current: dict[str, str | float] | None = None
        with matlib_path.open("r", encoding="utf-8", errors="ignore") as handle:
            for line in handle:
                text = line.strip()
                if text == "<BeginBlock>":
                    current = {}
                    continue
                if text == "<EndBlock>":
                    if current is not None:
                        block_name = current.get("BlockName")
                        if isinstance(block_name, str) and block_name:
                            entries[block_name] = current
                    current = None
                    continue
                if current is None or "=" not in text or not text.startswith("<"):
                    continue
                key_part, value_part = text.split("=", 1)
                key = key_part.strip().strip("<>").strip()
                value_text = value_part.strip()
                if value_text.startswith('"') and value_text.endswith('"'):
                    current[key] = value_text[1:-1]
                    continue
                try:
                    current[key] = float(value_text)
                except ValueError:
                    current[key] = value_text
        return entries

    def _analyze(self, femm: Any) -> None:
        try:
            femm.mi_analyze(1 if self.execution.hide_femm_windows else 0)
        except TypeError:
            femm.mi_analyze()

    def _sample_point(self, femm: Any, r_mm: float, z_mm: float) -> tuple[float, float]:
        values = femm.mo_getpointvalues(float(r_mm), float(z_mm))
        if len(values) < 3:
            raise RuntimeError("mo_getpointvalues returned too few values.")
        br_t = float(values[1])
        bz_t = float(values[2])
        if not np.isfinite(br_t) or not np.isfinite(bz_t):
            raise RuntimeError("Sampled field values must be finite.")
        return br_t, bz_t

    def _sample_shell_points(self, femm: Any, req: EvalRequest) -> tuple[tuple[float, ...], tuple[float, ...]]:
        shell_br: list[float] = []
        shell_bz: list[float] = []
        for r_mm, z_mm in zip(req.sample_r_mm, req.sample_z_mm, strict=True):
            br_t, bz_t = self._sample_point(femm, float(r_mm), float(z_mm))
            shell_br.append(br_t)
            shell_bz.append(bz_t)
        if len(shell_br) != len(req.sample_r_mm):
            raise RuntimeError("Shell sampling length mismatch.")
        return tuple(shell_br), tuple(shell_bz)

    def _finalize_result(
        self,
        req: EvalRequest,
        *,
        result: EvalResult,
        base_path: Path,
        artifact_paths: dict[str, str],
    ) -> EvalResult:
        persisted = req.save_artifacts or (result.status != _STATUS_OK and self.execution.keep_failure_files)
        result_with_paths = replace(result, artifact_paths=dict(artifact_paths))

        if persisted:
            result_path = base_path.with_name(f"{base_path.name}_eval_result.json")
            save_json(result_path, _result_to_json_dict(result_with_paths))
            artifact_paths["eval_result_json"] = str(result_path)
            result_with_paths = replace(result_with_paths, artifact_paths=dict(artifact_paths))
            return result_with_paths

        self._cleanup_base_artifacts(base_path)
        return replace(result_with_paths, artifact_paths={})

    def _cleanup_base_artifacts(self, base_path: Path) -> None:
        for path in (
            base_path.with_suffix(".fem"),
            base_path.with_suffix(".ans"),
            base_path.with_name(f"{base_path.name}_eval_result.json"),
        ):
            _remove_file_if_exists(path)

    def _timestamp_prefix(self) -> str:
        from datetime import datetime

        return datetime.now().strftime("%Y%m%d_%H%M%S")
