"""Pure-Python spline shape utilities."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike
from scipy.interpolate import BSpline

from femm_pole_opt.specs.problem_spec import ProblemSpec, ShapeFamilySpec


def _as_float64_array(values: ArrayLike, *, name: str) -> np.ndarray:
    array = np.asarray(values, dtype=np.float64)
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} must contain only finite values.")
    return array


def _as_1d_float64_array(values: ArrayLike, *, name: str) -> np.ndarray:
    array = _as_float64_array(values, name=name)
    if array.ndim != 1:
        raise ValueError(f"{name} must be one-dimensional.")
    return array


def _copy_readonly_1d(values: np.ndarray, *, name: str) -> np.ndarray:
    array = np.asarray(values, dtype=np.float64).copy()
    if array.ndim != 1:
        raise ValueError(f"{name} must be one-dimensional.")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name} must contain only finite values.")
    array.setflags(write=False)
    return array


def _validate_shape_family_spec(spec: ShapeFamilySpec) -> int:
    if spec.degree != 3:
        raise ValueError(f"ShapeFamilySpec.degree must be 3, got {spec.degree}.")
    if spec.native_n_ctrl < 5:
        raise ValueError(f"ShapeFamilySpec.native_n_ctrl must be at least 5, got {spec.native_n_ctrl}.")
    if len(spec.initial_native_coeff_mm) != spec.native_n_ctrl:
        raise ValueError("ShapeFamilySpec.initial_native_coeff_mm length must match native_n_ctrl.")
    if len(spec.ctrl_u) != spec.native_n_ctrl:
        raise ValueError("ShapeFamilySpec.ctrl_u length must match native_n_ctrl.")
    if len(spec.render_u) < 2:
        raise ValueError("ShapeFamilySpec.render_u must contain at least two points.")

    knot_vector = np.asarray(spec.knot_vector_u, dtype=np.float64)
    if knot_vector.ndim != 1:
        raise ValueError("ShapeFamilySpec.knot_vector_u must be one-dimensional.")
    if not np.all(np.diff(knot_vector) >= 0.0):
        raise ValueError("ShapeFamilySpec.knot_vector_u must be nondecreasing.")

    raw_count = len(spec.knot_vector_u) - spec.degree - 1
    expected_raw_count = spec.native_n_ctrl + 2
    if raw_count != expected_raw_count:
        raise ValueError(f"Expected {expected_raw_count} raw spline coefficients, got {raw_count}.")
    return raw_count


@dataclass(frozen=True)
class RenderedPoleFaces:
    """Rendered pole-face coordinates on the configured u-grid."""

    u: np.ndarray
    r_mm: np.ndarray
    s_mm: np.ndarray
    z_top_mm: np.ndarray
    z_bottom_mm: np.ndarray

    def __post_init__(self) -> None:
        object.__setattr__(self, "u", _copy_readonly_1d(self.u, name="u"))
        object.__setattr__(self, "r_mm", _copy_readonly_1d(self.r_mm, name="r_mm"))
        object.__setattr__(self, "s_mm", _copy_readonly_1d(self.s_mm, name="s_mm"))
        object.__setattr__(self, "z_top_mm", _copy_readonly_1d(self.z_top_mm, name="z_top_mm"))
        object.__setattr__(self, "z_bottom_mm", _copy_readonly_1d(self.z_bottom_mm, name="z_bottom_mm"))

        length = self.u.shape[0]
        for field_name in ("r_mm", "s_mm", "z_top_mm", "z_bottom_mm"):
            if getattr(self, field_name).shape[0] != length:
                raise ValueError("RenderedPoleFaces arrays must share the same length.")


def native_to_raw_bspline_coeffs(native_coeff_mm: ArrayLike, spec: ShapeFamilySpec) -> np.ndarray:
    """Map native coefficients onto the raw clamped cubic B-spline coefficients."""
    raw_count = _validate_shape_family_spec(spec)
    native = _as_1d_float64_array(native_coeff_mm, name="native_coeff_mm")
    if native.shape[0] != spec.native_n_ctrl:
        raise ValueError(f"native_coeff_mm must have length {spec.native_n_ctrl}.")

    raw = np.empty(raw_count, dtype=np.float64)
    raw[0] = native[0]
    raw[1] = native[0]
    raw[2:-1] = native[1:]
    raw[-1] = 0.0
    return raw


def make_bspline_from_native(native_coeff_mm: ArrayLike, spec: ShapeFamilySpec) -> BSpline:
    """Construct a non-extrapolating clamped cubic B-spline from native coefficients."""
    raw = native_to_raw_bspline_coeffs(native_coeff_mm, spec)
    knot_vector = _as_1d_float64_array(spec.knot_vector_u, name="spec.knot_vector_u")
    expected_knot_count = raw.shape[0] + spec.degree + 1
    if knot_vector.shape[0] != expected_knot_count:
        raise ValueError(
            f"Knot vector length must be {expected_knot_count} for degree {spec.degree} and {raw.shape[0]} coefficients."
        )
    return BSpline(t=knot_vector, c=raw, k=spec.degree, extrapolate=False)


def evaluate_s_mm(native_coeff_mm: ArrayLike, u: ArrayLike, spec: ShapeFamilySpec) -> np.ndarray:
    """Evaluate the pole-face displacement s(u) in millimeters."""
    u_array = _as_float64_array(u, name="u")
    if np.any((u_array < 0.0) | (u_array > 1.0)):
        raise ValueError("u must lie within [0, 1].")
    spline = make_bspline_from_native(native_coeff_mm, spec)
    values = np.asarray(spline(u_array), dtype=np.float64)
    return np.atleast_1d(values).copy()


def evaluate_ds_du(native_coeff_mm: ArrayLike, u: ArrayLike, spec: ShapeFamilySpec) -> np.ndarray:
    """Evaluate ds/du for the pole-face spline."""
    u_array = _as_float64_array(u, name="u")
    if np.any((u_array < 0.0) | (u_array > 1.0)):
        raise ValueError("u must lie within [0, 1].")
    derivative = make_bspline_from_native(native_coeff_mm, spec).derivative(1)
    values = np.asarray(derivative(u_array), dtype=np.float64)
    return np.atleast_1d(values).copy()


def render_pole_faces(problem: ProblemSpec, native_coeff_mm: ArrayLike, spec: ShapeFamilySpec) -> RenderedPoleFaces:
    """Render top and bottom pole faces on the configured u-grid."""
    render_u = _as_1d_float64_array(spec.render_u, name="spec.render_u")
    if np.any((render_u < 0.0) | (render_u > 1.0)):
        raise ValueError("spec.render_u must lie within [0, 1].")

    s_mm = evaluate_s_mm(native_coeff_mm, render_u, spec)
    pole_radius_mm = float(problem.geometry.pole_radius_mm)
    gap_mm = float(problem.geometry.pole_gap_mm)
    r_mm = render_u * pole_radius_mm
    z_top_mm = (gap_mm / 2.0) - s_mm
    z_bottom_mm = -(gap_mm / 2.0) + s_mm
    return RenderedPoleFaces(
        u=render_u.copy(),
        r_mm=r_mm.copy(),
        s_mm=s_mm.copy(),
        z_top_mm=z_top_mm.copy(),
        z_bottom_mm=z_bottom_mm.copy(),
    )


def check_rendered_faces_basic_validity(problem: ProblemSpec, faces: RenderedPoleFaces) -> None:
    """Validate basic numerical consistency of rendered pole faces."""
    del problem

    arrays = (faces.u, faces.r_mm, faces.s_mm, faces.z_top_mm, faces.z_bottom_mm)
    if not all(array.ndim == 1 for array in arrays):
        raise ValueError("Rendered face arrays must be one-dimensional.")
    if faces.u.shape[0] < 2:
        raise ValueError("Rendered faces must contain at least two points.")
    if not all(array.shape == faces.u.shape for array in arrays[1:]):
        raise ValueError("Rendered face arrays must share the same shape.")
    if not all(np.all(np.isfinite(array)) for array in arrays):
        raise ValueError("Rendered face arrays must be finite.")
    if not np.all(np.diff(faces.u) > 0.0):
        raise ValueError("u must be strictly increasing.")
    if not np.all(np.diff(faces.r_mm) > 0.0):
        raise ValueError("r_mm must be strictly increasing.")
    if not np.all(faces.z_top_mm > faces.z_bottom_mm):
        raise ValueError("z_top_mm must stay above z_bottom_mm.")
    if not np.allclose(faces.z_top_mm + faces.z_bottom_mm, 0.0, atol=1e-12, rtol=0.0):
        raise ValueError("Rendered faces must remain axisymmetric about z=0.")
