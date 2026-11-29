"""Portable, explicitly defined quantities from saved field samples; no FEM.

The caller supplies a detached package staging directory. Solver ROI metrics
retain their original quadrature weighting. Statistics of a slice or Z line
are arithmetic sample statistics, never estimates of a 3D volume metric.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import numpy as np

from .field_data import AXES, PLANES, _array, _coordinates, _open

FORMAT = "magnet-derived-quantities/1.0"
JSON_NAME = "derived_quantities.json"
ARRAYS_NAME = "derived_fields.npz"
WORKSPACE = Path(__file__).resolve().parents[2]


def _read_json(path):
    def reject(value):
        raise ValueError(f"Non-finite JSON value: {value}")
    return json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=reject)


def _sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sample_derivative(values, coordinates_mm, axis=-1):
    """Differentiate adjacent finite samples, matching web/field_math.js.

    Use quadratic interpolation with three points (also on nonuniform grids),
    two-point slope where only one adjacent neighbour exists, and NaN where no
    derivative exists. Missing samples are never replaced by zero or bridged.
    """
    points = np.asarray(coordinates_mm, dtype=float)
    values = np.moveaxis(np.asarray(values, dtype=float), axis, -1)
    if (points.ndim != 1 or len(points) < 2 or values.shape[-1] != len(points)
            or not np.isfinite(points).all() or np.any(np.diff(points) <= 0)):
        raise ValueError("微分座標は2点以上の、有限で単調増加する座標が必要です。")
    result = np.full(values.shape, np.nan)
    valid = np.isfinite(values)
    empty = np.zeros(values.shape[:-1], dtype=bool)
    for i in range(len(points)):
        left = valid[..., i-1] if i > 0 else empty
        right = valid[..., i+1] if i+1 < len(points) else empty
        stencils = []
        if i > 0 and i+1 < len(points):
            stencils.append((left & right, -1, 1))
        if i+1 < len(points):
            second = valid[..., i+2] if i+2 < len(points) else empty
            if i+2 < len(points):
                stencils.append((~left & right & second, 1, 2))
            stencils.append((~left & right & ~second, 1, None))
        if i > 0:
            second = valid[..., i-2] if i >= 2 else empty
            if i >= 2:
                stencils.append((left & ~right & second, -1, -2))
            stencils.append((left & ~right & ~second, -1, None))
        for chosen, a, b in stencils:
            chosen = chosen & valid[..., i]
            ha = (points[i+a]-points[i])*1e-3
            with np.errstate(invalid="ignore", over="ignore"):
                slope = (values[..., i+a]-values[..., i])/ha
                if b is not None:
                    hb = (points[i+b]-points[i])*1e-3
                    slope_b = (values[..., i+b]-values[..., i])/hb
                    slope = (hb*slope-ha*slope_b)/(hb-ha)
            result[..., i] = np.where(chosen & np.isfinite(slope), slope, result[..., i])
    return np.moveaxis(result, -1, axis)


def _statistics(values, selection=None):
    values = np.asarray(values, dtype=float)
    eligible = np.ones(values.shape, dtype=bool) if selection is None else np.asarray(selection, dtype=bool)
    finite = eligible & np.isfinite(values)
    sample = values[finite]
    counts = dict(selected_samples=int(np.count_nonzero(eligible)), finite_samples=int(sample.size),
                  unavailable_samples=int(np.count_nonzero(eligible & ~finite)))
    if not sample.size:
        return {**counts, "min": None, "max": None, "mean": None, "rms_deviation": None, "peak_to_peak": None}
    mean = float(np.mean(sample))
    deviation = sample-mean
    return {**counts, "min": float(np.min(sample)), "max": float(np.max(sample)), "mean": mean,
            "rms_deviation": float(np.sqrt(np.mean(deviation*deviation))),
            "peak_to_peak": float(np.max(sample)-np.min(sample))}


def _field_quantities(vectors):
    valid = np.isfinite(vectors).all(axis=-1)
    with np.errstate(invalid="ignore", over="ignore"):
        magnitude = np.hypot(np.hypot(vectors[..., 0], vectors[..., 1]), vectors[..., 2])
    valid &= np.isfinite(magnitude)
    magnitude = np.where(valid, magnitude, np.nan)
    # As in the viewer, all three B components must be finite for a sample
    # to contribute to any field quantity.
    result = {"B"+AXES[k]+"_T": np.where(valid, vectors[..., k], np.nan) for k in range(3)}
    result["magnitude_T"] = magnitude
    return result, valid


def _plane(path, plane, prefix, arrays):
    with _open(path) as data:
        u, v, ou, ov, fixed, bkey, mask_key = _coordinates(data, plane, prefix)
        vectors = _array(data, bkey)
        if vectors.shape != (len(v), len(u), 3):
            raise ValueError(f"{path.name}: 磁場配列と座標の形状が一致しません。")
        vectors = vectors[np.ix_(ov, ou)]
        u, v = u[ou], v[ov]
        roi = None
        if mask_key is not None:
            raw = data[mask_key]
            if raw.dtype.kind != "b" or raw.shape != (len(v), len(u)):
                raise ValueError(f"{mask_key}: 座標と同じ形状の真偽値マスクが必要です。")
            roi = raw[np.ix_(ov, ou)]
    field_id = prefix+"_"+plane
    iu, iv, fixed_index = PLANES[plane]
    quantities, valid = _field_quantities(vectors)
    norm = quantities["magnitude_T"]
    du = sample_derivative(norm, u, axis=1)
    dv = sample_derivative(norm, v, axis=0)
    quantities.update(d_magnitude_du_T_m=du, d_magnitude_dv_T_m=dv,
                      planar_gradient_magnitude_T_m=np.hypot(du, dv))
    arrays[field_id+"_u_mm"] = u
    arrays[field_id+"_v_mm"] = v
    arrays[field_id+"_valid_mask"] = valid
    if roi is not None:
        arrays[field_id+"_roi_mask"] = roi
    for key, value in quantities.items():
        arrays[field_id+"_"+key] = value
    metadata = dict(id=field_id, source_file=path.name, plane=plane,
                    u_axis=AXES[iu], v_axis=AXES[iv], fixed_axis=AXES[fixed_index], fixed_mm=fixed,
                    shape=[len(v), len(u)], bounds_mm=dict(u=[float(u[0]), float(u[-1])], v=[float(v[0]), float(v[-1])]),
                    sample_count=int(valid.size), valid_vector_samples=int(np.count_nonzero(valid)),
                    quantities={key: dict(array=field_id+"_"+key, unit="T/m" if key.endswith("T_m") else "T",
                                         all_samples=_statistics(value),
                                         **({"roi_samples": _statistics(value, roi)} if roi is not None else {}))
                                for key, value in quantities.items()},
                    arrays=dict(u=field_id+"_u_mm", v=field_id+"_v_mm", valid_mask=field_id+"_valid_mask",
                                **({"roi_mask": field_id+"_roi_mask"} if roi is not None else {})))
    return metadata


def _axis(path, arrays):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = ("z_mm", "Bx_T", "By_T", "Bz_T")
        if not set(columns) <= set(reader.fieldnames or []):
            raise ValueError("Z軸データに z_mm・Bx_T・By_T・Bz_T が必要です。")
        rows = list(reader)
    if len(rows) < 2:
        raise ValueError("Z軸データには2点以上の標本が必要です。")
    data = np.asarray([[float(row[key]) for key in columns] for row in rows])
    order = np.argsort(data[:, 0], kind="stable")
    data = data[order]
    z = data[:, 0]
    if not np.isfinite(z).all() or np.any(np.diff(z) <= 0):
        raise ValueError("Z軸座標は有限で重複しない値が必要です。")
    quantities, valid = _field_quantities(data[:, 1:])
    gradient = sample_derivative(quantities["magnitude_T"], z)
    quantities.update(d_magnitude_dz_T_m=gradient, abs_d_magnitude_dz_T_m=np.abs(gradient))
    arrays["axis_z_mm"] = z
    arrays["axis_valid_mask"] = valid
    for key, value in quantities.items():
        arrays["axis_"+key] = value
    return dict(source_file=path.name, line=dict(x_mm=0., y_mm=0.),
                bounds_mm=[float(z[0]), float(z[-1])], sample_count=len(z),
                arrays=dict(z="axis_z_mm", valid_mask="axis_valid_mask"),
                quantities={key: dict(array="axis_"+key, unit="T/m" if key.endswith("T_m") else "T",
                                      all_samples=_statistics(value)) for key, value in quantities.items()})


def _roi_samples(output, arrays):
    path = output/"roi_samples.npz"
    if not path.is_file():
        return dict(status="unavailable", reason="ROI積分点の磁場データが保存されていません。断面データから体積内の極値を推定しません。",
                    source_file=None, continuous_extrema_certified=False)
    with _open(path) as data:
        points, vectors, weights = (_array(data, key) for key in ("points_mm", "B_T", "weights"))
    if (points.ndim != 2 or points.shape[1] != 3 or vectors.shape != points.shape
            or weights.shape != (len(points),) or not 0 < len(points) <= 1_000_000
            or not np.isfinite(points).all() or not np.isfinite(weights).all()
            or np.any(weights < 0) or not np.sum(weights) > 0 or not np.isfinite(np.sum(weights))):
        raise ValueError("ROI積分点は有限なXYZ座標・対応磁場・非負の積分重みが必要です。")
    quantities, valid = _field_quantities(vectors)
    selected = weights > 0
    complete = bool(np.all(valid[selected]))
    normalized = weights/np.sum(weights)
    arrays["roi_samples_points_mm"] = points
    arrays["roi_samples_weights"] = weights
    arrays["roi_samples_valid_mask"] = valid
    summaries = {}
    for key, values in quantities.items():
        arrays["roi_samples_"+key] = values
        weighted = None
        if complete:
            v, w = values[selected], normalized[selected]
            mean = float(np.sum(v*w))
            rms = float(np.sqrt(np.sum(w*(v-mean)**2)))
            weighted = dict(mean=mean, rms_deviation=rms)
            if key == "magnitude_T" and mean > 0:
                weighted.update(relative_rms_ppm=rms/mean*1e6,
                                relative_peak_to_peak_ppm=float(np.ptp(v))/mean*1e6)
        summaries[key] = dict(array="roi_samples_"+key, unit="T", sampled=_statistics(values, selected),
                              weighted=weighted)
    shape = None
    for project_path in (output/"project.json", output/"field_state/project.json"):
        if project_path.is_file():
            shape = _read_json(project_path).get("roi", {}).get("shape")
            break
    quadrature = {}
    manifest = output/"field_manifest.json"
    if manifest.is_file():
        quadrature = _read_json(manifest).get("sampling", {}).get("roi_quadrature", {})
        if not isinstance(quadrature, dict):
            raise ValueError("ROI積分点の保存メタデータが不正です。")
    return dict(status="available" if complete else "incomplete", source_file=path.name,
                roi_shape=shape, measure="volume" if shape == "ellipsoid" else "area" if shape == "ellipse" else "saved_quadrature",
                weights_units=quadrature.get("weights_units", "mm^3" if shape == "ellipsoid" else "1" if shape == "ellipse" else "unspecified"),
                weights_sum=float(np.sum(weights)), saved_quadrature=quadrature,
                sample_count=len(points), positive_weight_samples=int(np.count_nonzero(selected)),
                valid_vector_samples=int(np.count_nonzero(valid)),
                definition="保存したROI積分点の極値・積分重み付き統計。min/maxは標本上の値で、連続領域の厳密な極値ではありません。",
                continuous_extrema_certified=False,
                missing_values="正の重みを持つ積分点に欠測があれば、重み付き統計は計算しません。",
                arrays=dict(points="roi_samples_points_mm", weights="roi_samples_weights", valid_mask="roi_samples_valid_mask"),
                quantities=summaries)


def write_derived_quantities(output_dir):
    """Write two new files into a detached package's output staging directory.

    Return the full JSON metadata. Input samples and solver metrics are never
    rewritten; repeated publication is rejected rather than overwriting data.
    """
    output = Path(output_dir).resolve()
    if any(output.is_relative_to((WORKSPACE/name).resolve()) for name in ("reference", "runs")):
        raise ValueError("派生量はコピー済みパッケージの作業フォルダにのみ保存してください。元の計算データは変更できません。")
    if not output.is_dir():
        raise ValueError("派生量の保存先にパッケージの作業フォルダを指定してください。")
    if any((output/name).exists() for name in (JSON_NAME, ARRAYS_NAME)):
        raise FileExistsError("派生量は既に保存されています。既存のデータは上書きしません。")
    arrays = {}
    planes = [_plane(output/"full_field.npz", "xz", "full", arrays)]
    planes.extend(_plane(output/"roi_sections.npz", plane, "roi", arrays) for plane in PLANES)
    axis = _axis(output/"center_axis.csv", arrays)
    roi_samples = _roi_samples(output, arrays)
    metrics = _read_json(output/"final_metrics.json")
    if not isinstance(metrics, dict):
        raise ValueError("ROI評価量はJSONオブジェクトである必要があります。")
    metadata = dict(format=FORMAT, arrays_file=ARRAYS_NAME, metadata_file=JSON_NAME,
        source_sha256={name: _sha(output/name) for name in ("full_field.npz", "roi_sections.npz", "center_axis.csv", "final_metrics.json", "roi_samples.npz") if (output/name).is_file()},
        units=dict(coordinates="mm", field="T", field_gradient="T/m"),
        definitions=dict(magnitude="sqrt(Bx² + By² + Bz²)",
            planar_gradient="断面内 |∇|B|| = sqrt((∂|B|/∂u)² + (∂|B|/∂v)²)。3次元勾配ではありません。",
            axis_gradient="Z軸上 x=y=0 の d|B|/dz とその絶対値。ROI全体のfit勾配とは異なります。",
            derivative="GUIと同じ連続する3点の2次補間差分（不等間隔対応）。2点のみは1次差分。有限な隣接値がなければ未定義。単位換算 mm→m。",
            masks="ROIマスクは統計の対象選択だけに使用。微分にはROI外も含む有限な保存隣接点を使用し、欠測点をまたぎません。",
            sample_statistics="保存標本の等重み算術統計。rms_deviation は平均からの偏差のRMS。体積積分・最適化用ROI評価量ではありません。",
            weighted_roi_metrics="final_metrics.json のソルバー評価量を値・キーとも変更せず保存。元のROI積分重み・定義を保持。",
            missing_values="NPZ中のNaNは未定義・欠測。JSONの空標本統計はnull。ゼロ埋めしません。"),
        weighted_roi_metrics=metrics, roi_samples=roi_samples, planes=planes, axis=axis,
        new_FEM_solves=0, full_3d_gradient_computed=False)
    # Validate strict JSON before publishing either output. The caller owns
    # staging cleanup if publication is interrupted by a filesystem error.
    encoded = json.dumps(metadata, ensure_ascii=False, indent=2, allow_nan=False)+"\n"
    with (output/ARRAYS_NAME).open("xb") as stream:
        np.savez_compressed(stream, **arrays)
    with (output/JSON_NAME).open("x", encoding="utf-8") as stream:
        stream.write(encoded)
    return metadata
