"""Read-only saved field grids; no solver, mesh, or executable case imports.

B_T is a flat row-major sequence of XYZ components (length ny*nx*3).
The optional mask is only the saved ROI mask, not a finite-value mask.
Non-finite field components become JSON null; coordinates must be finite.
"""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote
import zipfile

import numpy as np

MAX_ARCHIVE_BYTES = 128 * 1024 * 1024
MAX_POINTS = 1_000_000
PLANES = {"xz": (0, 2, 1), "yz": (1, 2, 0), "xy": (0, 1, 2)}
AXES = "xyz"


def _sources(root, run, case_id):
    root, run = Path(root).resolve(), Path(run).resolve()
    if not run.is_relative_to(root):
        raise ValueError("磁場データはワークスペース内だけを参照できます。")
    full = ("final_central_plane_map.npz",) if case_id == "d05_reference" else ("full_field_p5.npz", "full_field.npz")
    sections = () if case_id == "d05_reference" else ("p5_roi_sections.npz", "roi_sections.npz")
    for names, planes, prefix in ((full, ("xz",), "full"), (sections, tuple(PLANES), "roi")):
        for filename in names:
            path = (run / "output" / filename).resolve()
            if not path.is_relative_to(root):
                raise ValueError("磁場データの参照先がワークスペース外です。")
            if path.is_file():
                yield path, planes, prefix
                break


@contextmanager
def _open(path):
    try:
        if path.stat().st_size > MAX_ARCHIVE_BYTES:
            raise ValueError("磁場ファイルが読込上限を超えています。")
        with zipfile.ZipFile(path) as archive:
            members = archive.infolist()
            if len(members) > 64 or sum(item.file_size for item in members) > MAX_ARCHIVE_BYTES:
                raise ValueError("展開後の磁場データが読込上限を超えています。")
            if len({item.filename for item in members}) != len(members):
                raise ValueError("磁場ファイルの配列名が重複しています。")
        with np.load(path, allow_pickle=False) as data:
            yield data
    except (OSError, EOFError, zipfile.BadZipFile, ValueError) as exc:
        raise ValueError(f"保存磁場データ {path.name} を読み込めません: {exc}") from exc


def _array(data, key):
    if key not in data.files:
        raise ValueError(f"保存磁場データに {key} がありません。")
    value = data[key]
    if value.dtype.kind not in "fiu":
        raise ValueError(f"{key}: 実数の数値配列が必要です。")
    return np.asarray(value, dtype=np.float64)


def _axis(value, name):
    if value.ndim != 1 or value.size < 2 or not np.isfinite(value).all():
        raise ValueError(f"{name}: 2点以上の有限な一次元座標が必要です。")
    order = np.argsort(value, kind="stable")
    if np.any(np.diff(value[order]) <= 0):
        raise ValueError(f"{name}: 座標が重複しています。")
    return order


def _coordinates(data, plane, prefix):
    iu, iv, fixed_index = PLANES[plane]
    if prefix == "full":
        u, v = _array(data, "x_mm"), _array(data, "z_mm")
        fixed = 0.0
    else:
        points = _array(data, plane + "_points_mm")
        if points.ndim != 3 or points.shape[2] != 3 or not np.isfinite(points).all():
            raise ValueError(f"{plane}: 有限な [ny,nx,3] 座標が必要です。")
        if not points.shape[0] or not points.shape[1]:
            raise ValueError(f"{plane}: 空の格子です。")
        u, v = points[0, :, iu], points[:, 0, iv]
        fixed = float(points[0, 0, fixed_index])
        # This API represents a rectilinear plane, never a warped surface.
        if not (np.allclose(points[:, :, iu], u[None, :], rtol=0, atol=1e-9)
                and np.allclose(points[:, :, iv], v[:, None], rtol=0, atol=1e-9)
                and np.allclose(points[:, :, fixed_index], fixed, rtol=0, atol=1e-9)):
            raise ValueError(f"{plane}: 座標が直交平面格子ではありません。")
    ou, ov = _axis(u, AXES[iu]), _axis(v, AXES[iv])
    if len(u)*len(v) > MAX_POINTS:
        raise ValueError("磁場格子の点数が読込上限を超えています。")
    bkey = "B_T" if prefix == "full" else plane + "_B_T"
    if bkey not in data.files:
        raise ValueError(f"保存磁場データに {bkey} がありません。")
    mask_key = None if prefix == "full" else plane + "_mask"
    if mask_key not in data.files:
        mask_key = None
    return u, v, ou, ov, fixed, bkey, mask_key


def _metadata(root, path, case_id, plane, prefix, coordinates):
    iu, iv, fixed_index = PLANES[plane]
    fixed = coordinates[4]
    field_id = prefix + "_" + plane
    label = ("全体" if prefix == "full" else "ROI") + f" {plane.upper()}断面（{AXES[fixed_index].upper()}={fixed:g} mm）"
    return dict(id=field_id, label=label, plane=plane, u_axis=AXES[iu], v_axis=AXES[iv],
                fixed_axis=AXES[fixed_index], fixed_mm=fixed,
                source_file=path.relative_to(Path(root).resolve()).as_posix(),
                units={"coordinates": "mm", "field": "T"}, has_mask=coordinates[6] is not None,
                url=f"/api/fields/{quote(case_id, safe='')}/{field_id}")


def list_fields(root, run, case_id):
    """Describe only whitelisted saved files; never materialize field vectors."""
    fields = []
    for path, planes, prefix in _sources(root, run, case_id):
        with _open(path) as data:
            for plane in planes:
                coordinates = _coordinates(data, plane, prefix)
                fields.append(_metadata(root, path, case_id, plane, prefix, coordinates))
    return fields


def load_field(root, run, case_id, field_id):
    """Return finite JSON data, permuting vectors and masks with sorted axes."""
    for path, planes, prefix in _sources(root, run, case_id):
        for plane in planes:
            if field_id != prefix + "_" + plane:
                continue
            with _open(path) as data:
                coordinates = _coordinates(data, plane, prefix)
                u, v, ou, ov, fixed, bkey, mask_key = coordinates
                vectors = _array(data, bkey)
                if vectors.shape != (len(v), len(u), 3):
                    raise ValueError(f"{bkey}: 磁場配列と座標の形状が一致しません。")
                vectors = vectors[np.ix_(ov, ou)].reshape(-1)
                finite = np.isfinite(vectors)
                if finite.all():
                    values = vectors.tolist()
                else:
                    safe = vectors.astype(object)
                    safe[~finite] = None
                    values = safe.tolist()
                mask = None
                if mask_key is not None:
                    raw = data[mask_key]
                    if raw.dtype.kind != "b" or raw.shape != (len(v), len(u)):
                        raise ValueError(f"{mask_key}: 座標と同じ形状の真偽値マスクが必要です。")
                    mask = raw[np.ix_(ov, ou)].reshape(-1).tolist()
                result = _metadata(root, path, case_id, plane, prefix, coordinates)
                result.update(u_mm=u[ou].tolist(), v_mm=v[ov].tolist(), shape=[len(v), len(u)],
                              B_T=values, mask=mask)
                return result
    raise FileNotFoundError("登録済みの磁場データがありません。")
