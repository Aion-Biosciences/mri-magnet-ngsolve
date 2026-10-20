"""Pure-Python FEMM geometry planning and drawing helpers."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

import numpy as np

from femm_pole_opt.shape import RenderedPoleFaces, check_rendered_faces_basic_validity, render_pole_faces
from femm_pole_opt.specs.problem_spec import MeshPolicy, ProblemSpec, ShapeFamilySpec


PointRZ = tuple[float, float]

_GROUP_TOP_POLE = 10
_GROUP_BOTTOM_POLE = 11
_GROUP_TOP_MAGNET = 20
_GROUP_BOTTOM_MAGNET = 21
_GROUP_INNER_AIR = 30
_GROUP_ROI_AIR = 31
_GROUP_OUTER_AIR = 32


@dataclass(frozen=True)
class SegmentSpec:
    """Straight FEMM segment with an optional target element size."""

    start_r_mm: float
    start_z_mm: float
    end_r_mm: float
    end_z_mm: float
    mesh_size_mm: float | None = None
    group: int = 0


@dataclass(frozen=True)
class ArcSpec:
    """Circular arc FEMM segment."""

    start_r_mm: float
    start_z_mm: float
    end_r_mm: float
    end_z_mm: float
    angle_deg: float
    maxseg_deg: float
    select_r_mm: float
    select_z_mm: float
    group: int = 0


@dataclass(frozen=True)
class BlockLabelSpec:
    """Block label and block-property assignment."""

    name: str
    r_mm: float
    z_mm: float
    material_name: str
    mesh_size_mm: float
    magnetization_deg: float = 0.0
    group: int = 0
    is_outerspace: bool = False
    is_default: bool = False


@dataclass(frozen=True)
class FemmGeometryPlan:
    """Geometry plan used by the single-process FEMM evaluator."""

    rendered_faces: RenderedPoleFaces
    top_pole_polygon_rz: tuple[PointRZ, ...]
    bottom_pole_polygon_rz: tuple[PointRZ, ...]
    top_magnet_polygon_rz: tuple[PointRZ, ...]
    bottom_magnet_polygon_rz: tuple[PointRZ, ...]
    segments: tuple[SegmentSpec, ...]
    arcs: tuple[ArcSpec, ...]
    labels: tuple[BlockLabelSpec, ...]
    kelvin_zo_mm: float
    kelvin_ri_mm: float
    kelvin_ro_mm: float


def _as_point(point: PointRZ) -> PointRZ:
    return (float(point[0]), float(point[1]))


def _segment_key(start: PointRZ, end: PointRZ) -> tuple[PointRZ, PointRZ]:
    a = _as_point(start)
    b = _as_point(end)
    return (a, b) if a <= b else (b, a)


def _orientation(a: PointRZ, b: PointRZ, c: PointRZ) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(a: PointRZ, b: PointRZ, c: PointRZ) -> bool:
    tol = 1e-12
    return (
        min(a[0], c[0]) - tol <= b[0] <= max(a[0], c[0]) + tol
        and min(a[1], c[1]) - tol <= b[1] <= max(a[1], c[1]) + tol
    )


def _segments_intersect(a1: PointRZ, a2: PointRZ, b1: PointRZ, b2: PointRZ) -> bool:
    tol = 1e-12
    o1 = _orientation(a1, a2, b1)
    o2 = _orientation(a1, a2, b2)
    o3 = _orientation(b1, b2, a1)
    o4 = _orientation(b1, b2, a2)

    if abs(o1) <= tol and _on_segment(a1, b1, a2):
        return True
    if abs(o2) <= tol and _on_segment(a1, b2, a2):
        return True
    if abs(o3) <= tol and _on_segment(b1, a1, b2):
        return True
    if abs(o4) <= tol and _on_segment(b1, a2, b2):
        return True

    return (o1 > 0.0) != (o2 > 0.0) and (o3 > 0.0) != (o4 > 0.0)


def _assert_simple_polygon(points: tuple[PointRZ, ...], *, name: str) -> None:
    if len(points) < 3:
        raise ValueError(f"{name} must contain at least three vertices.")
    edges = [(points[index], points[(index + 1) % len(points)]) for index in range(len(points))]
    for i, (a1, a2) in enumerate(edges):
        for j, (b1, b2) in enumerate(edges):
            if j <= i:
                continue
            if len({i, j}) == 1:
                continue
            if (i + 1) % len(edges) == j or (j + 1) % len(edges) == i:
                continue
            if i == 0 and j == len(edges) - 1:
                continue
            if _segments_intersect(a1, a2, b1, b2):
                raise ValueError(f"{name} is self-intersecting.")


def _maxseg_deg_for_chord(radius_mm: float, target_length_mm: float) -> float:
    if radius_mm <= 0.0 or target_length_mm <= 0.0:
        raise ValueError("radius_mm and target_length_mm must be positive.")
    chord = min(target_length_mm, 2.0 * radius_mm)
    theta_rad = 2.0 * math.asin(min(1.0, chord / (2.0 * radius_mm)))
    theta_deg = math.degrees(theta_rad)
    return min(180.0, max(0.5, theta_deg))


def _merge_segment(
    merged: dict[tuple[PointRZ, PointRZ], SegmentSpec],
    *,
    start: PointRZ,
    end: PointRZ,
    mesh_size_mm: float | None,
    group: int,
) -> None:
    if np.allclose(start, end, atol=1e-12, rtol=0.0):
        return
    key = _segment_key(start, end)
    existing = merged.get(key)
    if existing is None:
        merged[key] = SegmentSpec(start[0], start[1], end[0], end[1], mesh_size_mm, group)
        return

    existing_mesh = existing.mesh_size_mm
    if existing_mesh is None:
        combined_mesh = mesh_size_mm
    elif mesh_size_mm is None:
        combined_mesh = existing_mesh
    else:
        combined_mesh = min(existing_mesh, mesh_size_mm)
    merged[key] = SegmentSpec(existing.start_r_mm, existing.start_z_mm, existing.end_r_mm, existing.end_z_mm, combined_mesh, existing.group)


def _interpolate_face_z(r_mm: float, face_r_mm: np.ndarray, face_z_mm: np.ndarray) -> float:
    return float(np.interp(r_mm, face_r_mm, face_z_mm))


def _validate_kelvin_envelope(problem: ProblemSpec) -> tuple[float, float, float]:
    boundary = problem.boundary
    if boundary.mode != "kelvin":
        raise NotImplementedError("Only Kelvin outer boundaries are implemented in Chapter 4.")
    if boundary.outerspace_zo_mm is None or boundary.outerspace_ri_mm is None or boundary.outerspace_ro_mm is None:
        raise ValueError("Kelvin boundary requires outerspace_zo_mm, outerspace_ri_mm, and outerspace_ro_mm.")

    zo = float(boundary.outerspace_zo_mm)
    ri = float(boundary.outerspace_ri_mm)
    ro = float(boundary.outerspace_ro_mm)
    if ri <= 0.0 or ro <= 0.0 or ri >= ro:
        raise ValueError("Kelvin radii must satisfy 0 < ri < ro.")

    geometry = problem.geometry
    if not np.isclose(float(geometry.air_radius_mm), ro, atol=1e-12, rtol=0.0):
        raise ValueError("geometry.air_radius_mm must match boundary.outerspace_ro_mm for Kelvin mode.")
    if not np.isclose(float(geometry.air_zmin_mm), zo - ro, atol=1e-12, rtol=0.0):
        raise ValueError("geometry.air_zmin_mm must equal boundary.outerspace_zo_mm - boundary.outerspace_ro_mm.")
    if not np.isclose(float(geometry.air_zmax_mm), zo + ro, atol=1e-12, rtol=0.0):
        raise ValueError("geometry.air_zmax_mm must equal boundary.outerspace_zo_mm + boundary.outerspace_ro_mm.")
    return zo, ri, ro


def build_femm_geometry_plan(
    problem: ProblemSpec,
    native_coeff_mm: tuple[float, ...],
    *,
    mesh_policy: MeshPolicy | None = None,
    shape_family_override: ShapeFamilySpec | None = None,
    magnetization_deg: float,
) -> FemmGeometryPlan:
    """Build a FEMM-ready geometry plan from the current problem configuration."""
    zo, ri, ro = _validate_kelvin_envelope(problem)
    mesh = mesh_policy or problem.mesh_policy_nominal
    shape_family = shape_family_override or problem.shape_family
    faces = render_pole_faces(problem, native_coeff_mm, shape_family)
    check_rendered_faces_basic_validity(problem, faces)

    geometry = problem.geometry
    pole_radius_mm = float(geometry.pole_radius_mm)
    magnet_radius_mm = float(geometry.magnet_radius_mm)
    pole_back_thickness_mm = float(geometry.pole_back_thickness_mm)
    magnet_thickness_mm = float(geometry.magnet_thickness_mm)
    gap_half_mm = float(geometry.pole_gap_mm) / 2.0
    sampling_radius_mm = float(problem.sampling_nominal.roi_radius_mm)

    top_back_z_mm = gap_half_mm + pole_back_thickness_mm
    bottom_back_z_mm = -gap_half_mm - pole_back_thickness_mm
    top_magnet_top_z_mm = top_back_z_mm + magnet_thickness_mm
    bottom_magnet_bottom_z_mm = bottom_back_z_mm - magnet_thickness_mm

    if np.any(top_back_z_mm - np.asarray(faces.z_top_mm, dtype=np.float64) <= 0.0):
        raise ValueError("Top pole thickness becomes non-positive.")
    if np.any(np.asarray(faces.z_bottom_mm, dtype=np.float64) - bottom_back_z_mm <= 0.0):
        raise ValueError("Bottom pole thickness becomes non-positive.")
    if float(faces.z_top_mm[0]) <= sampling_radius_mm or float(faces.z_bottom_mm[0]) >= -sampling_radius_mm:
        raise ValueError("The ROI sphere does not fit inside the gap for the requested shape.")

    top_face_points = tuple((float(r), float(z)) for r, z in zip(faces.r_mm, faces.z_top_mm, strict=True))
    bottom_face_points = tuple((float(r), float(z)) for r, z in zip(faces.r_mm, faces.z_bottom_mm, strict=True))

    top_pole_polygon = (
        (0.0, top_back_z_mm),
        (pole_radius_mm, top_back_z_mm),
        (pole_radius_mm, float(faces.z_top_mm[-1])),
        *tuple(reversed(top_face_points[:-1])),
    )
    bottom_pole_polygon = (
        *bottom_face_points,
        (pole_radius_mm, bottom_back_z_mm),
        (0.0, bottom_back_z_mm),
    )
    top_magnet_polygon = (
        (0.0, top_back_z_mm),
        (magnet_radius_mm, top_back_z_mm),
        (magnet_radius_mm, top_magnet_top_z_mm),
        (0.0, top_magnet_top_z_mm),
    )
    bottom_magnet_polygon = (
        (0.0, bottom_magnet_bottom_z_mm),
        (magnet_radius_mm, bottom_magnet_bottom_z_mm),
        (magnet_radius_mm, bottom_back_z_mm),
        (0.0, bottom_back_z_mm),
    )

    _assert_simple_polygon(top_pole_polygon, name="top_pole_polygon")
    _assert_simple_polygon(bottom_pole_polygon, name="bottom_pole_polygon")
    _assert_simple_polygon(top_magnet_polygon, name="top_magnet_polygon")
    _assert_simple_polygon(bottom_magnet_polygon, name="bottom_magnet_polygon")

    merged_segments: dict[tuple[PointRZ, PointRZ], SegmentSpec] = {}

    for start, end in zip(top_face_points[:-1], top_face_points[1:], strict=True):
        _merge_segment(merged_segments, start=start, end=end, mesh_size_mm=mesh.mesh_pole_tip_mm, group=_GROUP_TOP_POLE)
    for start, end in zip(bottom_face_points[:-1], bottom_face_points[1:], strict=True):
        _merge_segment(merged_segments, start=start, end=end, mesh_size_mm=mesh.mesh_pole_tip_mm, group=_GROUP_BOTTOM_POLE)

    _merge_segment(merged_segments, start=(0.0, float(faces.z_top_mm[0])), end=(0.0, top_back_z_mm), mesh_size_mm=mesh.mesh_pole_bulk_mm, group=_GROUP_TOP_POLE)
    _merge_segment(merged_segments, start=(0.0, top_back_z_mm), end=(pole_radius_mm, top_back_z_mm), mesh_size_mm=min(mesh.mesh_pole_bulk_mm, mesh.mesh_magnet_mm), group=_GROUP_TOP_POLE)
    _merge_segment(merged_segments, start=(pole_radius_mm, top_back_z_mm), end=(pole_radius_mm, float(faces.z_top_mm[-1])), mesh_size_mm=mesh.mesh_pole_tip_mm, group=_GROUP_TOP_POLE)

    _merge_segment(merged_segments, start=(0.0, float(faces.z_bottom_mm[0])), end=(0.0, bottom_back_z_mm), mesh_size_mm=mesh.mesh_pole_bulk_mm, group=_GROUP_BOTTOM_POLE)
    _merge_segment(merged_segments, start=(0.0, bottom_back_z_mm), end=(pole_radius_mm, bottom_back_z_mm), mesh_size_mm=min(mesh.mesh_pole_bulk_mm, mesh.mesh_magnet_mm), group=_GROUP_BOTTOM_POLE)
    _merge_segment(merged_segments, start=(pole_radius_mm, float(faces.z_bottom_mm[-1])), end=(pole_radius_mm, bottom_back_z_mm), mesh_size_mm=mesh.mesh_pole_tip_mm, group=_GROUP_BOTTOM_POLE)

    magnet_segments = (
        ((0.0, top_back_z_mm), (0.0, top_magnet_top_z_mm)),
        ((0.0, top_magnet_top_z_mm), (magnet_radius_mm, top_magnet_top_z_mm)),
        ((magnet_radius_mm, top_magnet_top_z_mm), (magnet_radius_mm, top_back_z_mm)),
        ((0.0, bottom_magnet_bottom_z_mm), (magnet_radius_mm, bottom_magnet_bottom_z_mm)),
        ((magnet_radius_mm, bottom_magnet_bottom_z_mm), (magnet_radius_mm, bottom_back_z_mm)),
        ((0.0, bottom_magnet_bottom_z_mm), (0.0, bottom_back_z_mm)),
    )
    for start, end in magnet_segments:
        _merge_segment(merged_segments, start=start, end=end, mesh_size_mm=mesh.mesh_magnet_mm, group=_GROUP_TOP_MAGNET if start[1] >= 0.0 else _GROUP_BOTTOM_MAGNET)

    _merge_segment(merged_segments, start=(0.0, sampling_radius_mm), end=(0.0, -sampling_radius_mm), mesh_size_mm=mesh.mesh_roi_mm, group=_GROUP_ROI_AIR)
    _merge_segment(merged_segments, start=(0.0, sampling_radius_mm), end=(0.0, float(faces.z_top_mm[0])), mesh_size_mm=mesh.mesh_gap_mm, group=_GROUP_INNER_AIR)
    _merge_segment(merged_segments, start=(0.0, float(faces.z_bottom_mm[0])), end=(0.0, -sampling_radius_mm), mesh_size_mm=mesh.mesh_gap_mm, group=_GROUP_INNER_AIR)
    _merge_segment(merged_segments, start=(0.0, top_magnet_top_z_mm), end=(0.0, ri), mesh_size_mm=mesh.mesh_gap_mm, group=_GROUP_INNER_AIR)
    _merge_segment(merged_segments, start=(0.0, -ri), end=(0.0, bottom_magnet_bottom_z_mm), mesh_size_mm=mesh.mesh_gap_mm, group=_GROUP_INNER_AIR)
    _merge_segment(merged_segments, start=(0.0, ri), end=(0.0, ro), mesh_size_mm=mesh.mesh_outer_air_mm, group=_GROUP_OUTER_AIR)
    _merge_segment(merged_segments, start=(0.0, -ro), end=(0.0, -ri), mesh_size_mm=mesh.mesh_outer_air_mm, group=_GROUP_OUTER_AIR)

    arcs = (
        ArcSpec(
            start_r_mm=0.0,
            start_z_mm=-sampling_radius_mm,
            end_r_mm=0.0,
            end_z_mm=sampling_radius_mm,
            angle_deg=180.0,
            maxseg_deg=_maxseg_deg_for_chord(sampling_radius_mm, mesh.mesh_roi_mm),
            select_r_mm=sampling_radius_mm / math.sqrt(2.0),
            select_z_mm=sampling_radius_mm / math.sqrt(2.0),
            group=_GROUP_ROI_AIR,
        ),
        ArcSpec(
            start_r_mm=0.0,
            start_z_mm=zo - ri,
            end_r_mm=0.0,
            end_z_mm=zo + ri,
            angle_deg=180.0,
            maxseg_deg=_maxseg_deg_for_chord(ri, mesh.mesh_gap_mm),
            select_r_mm=ri / math.sqrt(2.0),
            select_z_mm=zo + (ri / math.sqrt(2.0)),
            group=_GROUP_INNER_AIR,
        ),
        ArcSpec(
            start_r_mm=0.0,
            start_z_mm=zo - ro,
            end_r_mm=0.0,
            end_z_mm=zo + ro,
            angle_deg=180.0,
            maxseg_deg=_maxseg_deg_for_chord(ro, mesh.mesh_outer_air_mm),
            select_r_mm=ro / math.sqrt(2.0),
            select_z_mm=zo + (ro / math.sqrt(2.0)),
            group=_GROUP_OUTER_AIR,
        ),
    )

    top_pole_label_r = min(pole_radius_mm * 0.5, pole_radius_mm - 1e-6)
    top_pole_face_z = _interpolate_face_z(top_pole_label_r, np.asarray(faces.r_mm, dtype=np.float64), np.asarray(faces.z_top_mm, dtype=np.float64))
    bottom_pole_label_r = min(pole_radius_mm * 0.5, pole_radius_mm - 1e-6)
    bottom_pole_face_z = _interpolate_face_z(bottom_pole_label_r, np.asarray(faces.r_mm, dtype=np.float64), np.asarray(faces.z_bottom_mm, dtype=np.float64))

    labels = (
        BlockLabelSpec(
            name="top_pole",
            r_mm=top_pole_label_r,
            z_mm=0.5 * (top_pole_face_z + top_back_z_mm),
            material_name=problem.materials_nominal.pole.material_name,
            mesh_size_mm=mesh.mesh_pole_bulk_mm,
            group=_GROUP_TOP_POLE,
        ),
        BlockLabelSpec(
            name="bottom_pole",
            r_mm=bottom_pole_label_r,
            z_mm=0.5 * (bottom_pole_face_z + bottom_back_z_mm),
            material_name=problem.materials_nominal.pole.material_name,
            mesh_size_mm=mesh.mesh_pole_bulk_mm,
            group=_GROUP_BOTTOM_POLE,
        ),
        BlockLabelSpec(
            name="top_magnet",
            r_mm=magnet_radius_mm * 0.5,
            z_mm=0.5 * (top_back_z_mm + top_magnet_top_z_mm),
            material_name=problem.materials_nominal.magnet_top.material_name,
            mesh_size_mm=mesh.mesh_magnet_mm,
            magnetization_deg=magnetization_deg,
            group=_GROUP_TOP_MAGNET,
        ),
        BlockLabelSpec(
            name="bottom_magnet",
            r_mm=magnet_radius_mm * 0.5,
            z_mm=0.5 * (bottom_back_z_mm + bottom_magnet_bottom_z_mm),
            material_name=problem.materials_nominal.magnet_bottom.material_name,
            mesh_size_mm=mesh.mesh_magnet_mm,
            magnetization_deg=magnetization_deg,
            group=_GROUP_BOTTOM_MAGNET,
        ),
        BlockLabelSpec(
            name="roi_air",
            r_mm=max(0.25 * sampling_radius_mm, 1e-6),
            z_mm=0.0,
            material_name=problem.materials_nominal.air.material_name,
            mesh_size_mm=mesh.mesh_roi_mm,
            group=_GROUP_ROI_AIR,
        ),
        BlockLabelSpec(
            name="inner_air",
            r_mm=max(0.5 * (sampling_radius_mm + pole_radius_mm), sampling_radius_mm + 1e-6),
            z_mm=0.0,
            material_name=problem.materials_nominal.air.material_name,
            mesh_size_mm=mesh.mesh_gap_mm,
            group=_GROUP_INNER_AIR,
            is_default=True,
        ),
        BlockLabelSpec(
            name="outer_air",
            r_mm=0.5 * (ri + ro),
            z_mm=zo,
            material_name=problem.materials_nominal.air.material_name,
            mesh_size_mm=mesh.mesh_outer_air_mm,
            group=_GROUP_OUTER_AIR,
            is_outerspace=True,
        ),
    )

    return FemmGeometryPlan(
        rendered_faces=faces,
        top_pole_polygon_rz=top_pole_polygon,
        bottom_pole_polygon_rz=bottom_pole_polygon,
        top_magnet_polygon_rz=top_magnet_polygon,
        bottom_magnet_polygon_rz=bottom_magnet_polygon,
        segments=tuple(merged_segments.values()),
        arcs=arcs,
        labels=labels,
        kelvin_zo_mm=zo,
        kelvin_ri_mm=ri,
        kelvin_ro_mm=ro,
    )


def draw_geometry_plan(femm: Any, plan: FemmGeometryPlan) -> None:
    """Draw a geometry plan into the active FEMM magnetics document."""
    points: set[PointRZ] = set()
    for segment in plan.segments:
        points.add((segment.start_r_mm, segment.start_z_mm))
        points.add((segment.end_r_mm, segment.end_z_mm))
    for arc in plan.arcs:
        points.add((arc.start_r_mm, arc.start_z_mm))
        points.add((arc.end_r_mm, arc.end_z_mm))

    for r_mm, z_mm in sorted(points):
        femm.mi_addnode(r_mm, z_mm)

    for segment in plan.segments:
        femm.mi_addsegment(segment.start_r_mm, segment.start_z_mm, segment.end_r_mm, segment.end_z_mm)
        if segment.mesh_size_mm is not None:
            femm.mi_selectsegment(0.5 * (segment.start_r_mm + segment.end_r_mm), 0.5 * (segment.start_z_mm + segment.end_z_mm))
            femm.mi_setsegmentprop("", float(segment.mesh_size_mm), 0, 0, int(segment.group))
            femm.mi_clearselected()

    for arc in plan.arcs:
        femm.mi_addarc(arc.start_r_mm, arc.start_z_mm, arc.end_r_mm, arc.end_z_mm, arc.angle_deg, arc.maxseg_deg)
        femm.mi_selectarcsegment(arc.select_r_mm, arc.select_z_mm)
        femm.mi_setarcsegmentprop(arc.maxseg_deg, "", 0, int(arc.group))
        femm.mi_clearselected()

    for label in plan.labels:
        femm.mi_addblocklabel(label.r_mm, label.z_mm)
        femm.mi_selectlabel(label.r_mm, label.z_mm)
        femm.mi_setblockprop(
            label.material_name,
            0,
            float(label.mesh_size_mm),
            "",
            float(label.magnetization_deg),
            int(label.group),
            0,
        )
        if label.is_outerspace:
            femm.mi_attachouterspace()
        if label.is_default:
            femm.mi_attachdefault()
        femm.mi_clearselected()
