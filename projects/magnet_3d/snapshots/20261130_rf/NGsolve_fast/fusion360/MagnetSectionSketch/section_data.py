"""Read a saved Magnet Studio optimization and select its exact XZ section.

This module uses only Python's standard library. It never imports NGSolve,
executes a result's source, follows a run reference, or writes a file. Geometry
is taken from the saved final ``project.bodies`` (not the input array recipe).

Public functions return caller-owned dictionaries. ``build_section`` does not
modify the loaded result. All coordinates and radii in the returned plan are
millimetres; the Fusion adapter is responsible for converting them to cm.

Supported sources: an automatically archived optimization JSON, or the GUI's
plain computed-project JSON export. An export alone does not certify optimizer
status or metrics; those are shown only after a full match to a valid archive.
Supported geometry: XZ polygons, Y-axis cylinders, circular support sections,
and recursive unions of those shapes. Union boundaries are evaluated by the
Fusion geometry kernel, preserving exact circles and arcs.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import re


JST = timezone(timedelta(hours=9), "JST")
DEPTH_TOLERANCE_MM = 1e-8
_LENGTH_TOLERANCE_MM = 1e-9
_AREA_TOLERANCE_MM2 = 1e-10
_MAX_FILE_BYTES = 32 * 1024 * 1024
_MAX_BODIES = 2000
_MAX_LEAVES = 10000
_MAX_POLYGON_VERTICES = 2048
_JOB_ID = re.compile(r"gui_[0-9]{8}_[0-9]{6}_[a-f0-9]{8}")


class SectionDataError(ValueError):
    """A saved result or requested section cannot be represented safely."""


def _object(value, label):
    if not isinstance(value, dict):
        raise SectionDataError(f"{label}: JSONオブジェクトである必要があります。")
    return value


def _number(value, label, positive=False, nonnegative=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SectionDataError(f"{label}: 有限の数値が必要です。")
    try:
        finite = math.isfinite(value)
    except (OverflowError, ValueError):
        finite = False
    if not finite:
        raise SectionDataError(f"{label}: 有限の数値が必要です。")
    if positive and value <= 0:
        raise SectionDataError(f"{label}: 0より大きい値が必要です。")
    if nonnegative and value < 0:
        raise SectionDataError(f"{label}: 0以上の値が必要です。")
    return value


def _vector(value, size, label):
    if not isinstance(value, list) or len(value) != size:
        raise SectionDataError(f"{label}: {size}成分の座標が必要です。")
    return [_number(v, label) for v in value]


def _interval(value, label):
    interval = _vector(value, 2, label)
    if interval[1] <= interval[0]:
        raise SectionDataError(f"{label}: 開始値 < 終了値にしてください。")
    return interval


def _cross(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])


def _on_segment(a, b, p):
    return abs(_cross(a, b, p)) <= _AREA_TOLERANCE_MM2 and all(
        min(a[k], b[k])-_LENGTH_TOLERANCE_MM <= p[k] <= max(a[k], b[k])+_LENGTH_TOLERANCE_MM
        for k in (0, 1)
    )


def _polygon(value, label):
    if not isinstance(value, list) or not 3 <= len(value) <= _MAX_POLYGON_VERTICES:
        raise SectionDataError(f"{label}: 断面頂点は3〜{_MAX_POLYGON_VERTICES}個にしてください。")
    points = [_vector(p, 2, label) for p in value]
    # Use a translated origin to avoid cancellation at large model offsets.
    origin = points[0]
    area = sum(_cross(origin, a, b) for a, b in zip(points, points[1:]+points[:1]))/2
    if not math.isfinite(area) or abs(area) < _AREA_TOLERANCE_MM2:
        raise SectionDataError(f"{label}: 断面面積がゼロまたは数値範囲外です。")
    count = len(points)
    for i, a in enumerate(points):
        b = points[(i+1) % count]
        if math.dist(a, b) <= _LENGTH_TOLERANCE_MM:
            raise SectionDataError(f"{label}: 長さゼロの辺があります。")
        for j in range(i+1, count):
            if j == i+1 or (i == 0 and j == count-1):
                continue
            c, d = points[j], points[(j+1) % count]
            # Bounding-box rejection keeps common larger polygons inexpensive.
            if any(max(a[k], b[k])+_LENGTH_TOLERANCE_MM < min(c[k], d[k]) or
                   max(c[k], d[k])+_LENGTH_TOLERANCE_MM < min(a[k], b[k]) for k in (0, 1)):
                continue
            ac, ad, ca, cb = _cross(a, b, c), _cross(a, b, d), _cross(c, d, a), _cross(c, d, b)
            opposite_ab = (ac < 0 < ad) or (ad < 0 < ac)
            opposite_cd = (ca < 0 < cb) or (cb < 0 < ca)
            if (opposite_ab and opposite_cd) or any((
                _on_segment(a, b, c), _on_segment(a, b, d),
                _on_segment(c, d, a), _on_segment(c, d, b),
            )):
                raise SectionDataError(f"{label}: 断面が自己交差しています。")
    return points


def _leaves(geometry, label, counter, level=0):
    g = _object(geometry, label)
    if level > 16:
        raise SectionDataError(f"{label}: 結合形状の入れ子が深すぎます。")
    kind = g.get("kind")
    if kind == "union":
        parts = g.get("parts")
        if not isinstance(parts, list) or not parts or len(parts) > _MAX_LEAVES:
            raise SectionDataError(f"{label}: 結合する形状の一覧が不正です。")
        # A parent's interval is informational; each child controls occupancy.
        if "y_interval_mm" in g:
            _interval(g["y_interval_mm"], label+"/奥行区間")
        for index, part in enumerate(parts):
            yield from _leaves(part, f"{label}/{index+1}", counter, level+1)
        return
    if kind not in ("prism", "cylinder", "arc_support"):
        raise SectionDataError(f"{label}: 未対応の形状種類 {kind!r} です。")
    counter[0] += 1
    if counter[0] > _MAX_LEAVES:
        raise SectionDataError(f"構成形状は{_MAX_LEAVES}個までです。")
    ys = _interval(g.get("y_interval_mm"), label+"/奥行区間")
    if kind == "prism":
        primitive = {"kind": "polygon", "points": _polygon(g.get("vertices_mm"), label)}
    elif kind == "cylinder":
        primitive = {"kind": "circle", "center": _vector(g.get("center_xz_mm"), 2, label+"/円中心"),
                     "radius": _number(g.get("radius_mm"), label+"/半径", positive=True)}
    else:
        radius = _number(g.get("radius_mm"), label+"/円弧半径", positive=True)
        thickness = _number(g.get("thickness_mm"), label+"/厚み", positive=True)
        angle = _number(g.get("alpha_rad"), label+"/支持角")
        side = _number(g.get("side"), label+"/左右符号")
        if side not in (-1, 1):
            raise SectionDataError(f"{label}: 左右符号 side は -1 または 1 が必要です。")
        if not -math.pi/2 < angle < math.asin(min(1., thickness/radius)):
            raise SectionDataError(f"{label}: 支持角は-90度より大きく、円弧の面積と残厚を確保する範囲が必要です。")
        pivot = [_number(g.get("pivot_x_mm"), label+"/回転中心X"),
                 _number(g.get("z_offset_mm", 0), label+"/高さ")]
        primitive = {"kind": "arc_support", "pivot": pivot, "side": side,
                     "radius": radius, "thickness": thickness, "alpha_rad": angle}
    yield {"y_interval_mm": ys, "primitive": primitive}


def _body_sections(project):
    bodies = project.get("bodies")
    if not isinstance(bodies, list) or not 1 <= len(bodies) <= _MAX_BODIES:
        raise SectionDataError(f"部品は1〜{_MAX_BODIES}個である必要があります。")
    seen = set()
    counter = [0]
    output = []
    for body in bodies:
        body = _object(body, "部品")
        identifier = body.get("id")
        if not isinstance(identifier, str) or not identifier.strip() or identifier in seen:
            raise SectionDataError("部品IDが空または重複しています。")
        seen.add(identifier)
        name = body.get("name", identifier)
        if not isinstance(name, str) or not name.strip():
            raise SectionDataError(f"{identifier}: 部品名が不正です。")
        if body.get("role") not in ("magnet", "yoke"):
            raise SectionDataError(f"{name}: 未対応の部品種別です。")
        sections = list(_leaves(body.get("geometry"), name, counter))
        output.append({"id": identifier, "name": name, "role": body["role"], "sections": sections})
    return output


def _aware_date(value, label):
    if not isinstance(value, str):
        raise SectionDataError(f"{label}: タイムゾーン付きの日時が必要です。")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("missing timezone")
        parsed.timestamp()
    except (ValueError, OverflowError, OSError) as exc:
        raise SectionDataError(f"{label}: タイムゾーン付きの有効な日時が必要です。") from exc
    return parsed


def _reject_constant(value):
    raise SectionDataError(f"JSONに非有限数 {value} が含まれています。")


def _unique_keys(pairs):
    output = {}
    for key, value in pairs:
        if key in output:
            raise SectionDataError(f"JSONの項目 {key!r} が重複しています。")
        output[key] = value
    return output


def _same_json(first, second):
    """JSON numeric equivalence, with booleans distinct from numbers.

    Browser JSON.stringify emits 30 for a Python 30.0. The file-level archive
    digest remains strict; only matching an export to an archive uses this.
    """
    if isinstance(first, bool) or isinstance(second, bool):
        return type(first) is type(second) and first == second
    if isinstance(first, (int, float)) and isinstance(second, (int, float)):
        return first == second
    if type(first) is not type(second):
        return False
    if isinstance(first, dict):
        return first.keys() == second.keys() and all(_same_json(first[key], second[key]) for key in first)
    if isinstance(first, list):
        return len(first) == len(second) and all(_same_json(a, b) for a, b in zip(first, second))
    return first == second


def load_result(path, archives_directory=None):
    """Read an archive or GUI export without changing or following run files.

    ``project`` is the original final snapshot, ``archive`` its metadata.
    ``started_timestamp`` is a numeric UTC instant for ordering; displayed
    ``started_at_jst`` is recomputed from the authoritative ``started_at``.
    ``archives_directory`` is an explicitly configured result folder, not a
    path taken from the JSON. Matching uses all project values, not just the
    job ID or geometry. Standalone exports report unknown time/status/metrics.
    """
    source_path = Path(path).expanduser().resolve()
    try:
        if source_path.stat().st_size > _MAX_FILE_BYTES:
            raise SectionDataError("結果JSONが32 MiBを超えています。")
        raw = source_path.read_bytes()
        if len(raw) > _MAX_FILE_BYTES:
            raise SectionDataError("結果JSONが32 MiBを超えています。")
        record = json.loads(raw.decode("utf-8-sig"), parse_constant=_reject_constant, object_pairs_hook=_unique_keys)
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise SectionDataError(f"結果JSONを読み込めません: {exc}") from exc
    record = _object(record, "保存結果")
    # A malformed archive must never fall back to an unchecked export.
    is_export = 'format' not in record and 'project' not in record and 'schema_version' in record
    if is_export:
        project = record
        archive = {}
    else:
        if record.get("format") != "magnet-studio-project" or type(record.get("version")) is not int or record["version"] != 1:
            raise SectionDataError("Magnet Studioの自動保存結果、または計算済み形状のGUI出力JSONを選択してください。")
        archive = record.get("result_archive")
        if not isinstance(archive, dict) or not archive:
            raise SectionDataError("最適化結果の自動保存JSONを選択してください。手動保存した条件には対応していません。")
        project = _object(record.get("project"), "最適化結果の形状")
    try:
        canonical = json.dumps(project, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        # Check non-finite values in the metadata too (including 1e999).
        json.dumps(record, allow_nan=False)
    except (ValueError, TypeError, OverflowError, RecursionError) as exc:
        raise SectionDataError("JSONに非有限数または不正な値が含まれています。") from exc
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if not is_export and (not isinstance(record.get("digest"), str) or record["digest"] != digest):
        raise SectionDataError("保存した形状のSHA256が一致しません。変更されていない結果JSONを選択してください。")
    if project.get("schema_version") != "1.0" or project.get("units") != {"length": "mm", "angle": "deg", "field": "T"}:
        raise SectionDataError("対応する形状スキーマは1.0、保存単位はmm / deg / Tです。")
    if not isinstance(project.get("name"), str) or not project["name"].strip():
        raise SectionDataError("保存したプロジェクト名が不正です。")
    source = _object(project.get("source"), "結果の出典")
    result_id = source.get('run_id') if is_export else archive.get("result_id")
    if (not isinstance(result_id, str) or not _JOB_ID.fullmatch(result_id) or
            (not is_export and archive.get("job_id") != result_id) or source.get("run_id") != result_id or
            source.get("computed") is not True):
        raise SectionDataError("最適化結果と形状の計算IDが一致しないか、計算済み形状ではありません。")
    status, started, metrics = 'unknown', None, {}
    if not is_export:
        status = archive.get("optimization_status")
        if status not in ("converged", "iteration_limit", "not_converged"):
            raise SectionDataError("最適化の終了状態が不明です。")
        started = _aware_date(archive.get("started_at"), "計算開始日時")
        metrics = _object(archive.get("metrics"), "保存指標")
        _number(metrics.get("total_RMS_ppm"), "傾斜込みRMS [ppm]", nonnegative=True)
        _number(metrics.get("mean_mT"), "平均 |B| [mT]", nonnegative=True)
    sections = _body_sections(project)
    intervals = [leaf["y_interval_mm"] for body in sections for leaf in body["sections"]]
    depth_bounds = [min(pair[0] for pair in intervals), max(pair[1] for pair in intervals)]
    loaded = {
        "path": str(source_path), "filename": source_path.name,
        "file_sha256": hashlib.sha256(raw).hexdigest(), "project_digest": digest,
        "project": project, "archive": archive, "result_id": result_id,
        "name": project["name"], "started_at": archive.get("started_at"),
        "started_at_jst": started.astimezone(JST).isoformat() if started else None,
        "started_timestamp": started.timestamp() if started else None,
        "optimization_status": status, "metrics": copy.deepcopy(metrics),
        "depth_bounds_mm": depth_bounds, "body_count": len(sections),
        "magnet_count": sum(body["role"] == "magnet" for body in sections),
        "yoke_count": sum(body["role"] == "yoke" for body in sections),
        "input_format": 'gui_export' if is_export else 'archive',
        "result_verification": 'unverified_geometry' if is_export else 'archive_integrity',
    }
    if is_export and archives_directory is not None:
        for candidate in discover_results(archives_directory):
            if candidate['result_id'] == result_id and _same_json(candidate['project'], project):
                for key in ('archive', 'metrics', 'optimization_status', 'started_at', 'started_at_jst', 'started_timestamp'):
                    loaded[key] = copy.deepcopy(candidate[key])
                loaded['result_verification'] = 'matched_archive'
                loaded['archive_match'] = {key: candidate[key] for key in ('path', 'file_sha256', 'project_digest')}
                break
    return loaded


def discover_results(directory):
    """Return valid result_*.json archives ordered by actual calculation start.

    Invalid files are ignored here; explicitly selecting one with load_result
    reports its concrete error. No filesystem timestamps or filename dates are
    used to determine the latest optimization.
    """
    root = Path(directory).expanduser()
    if not root.is_dir():
        return []
    results = []
    for path in root.glob("result_*.json"):
        try:
            loaded = load_result(path)
            if loaded['input_format'] == 'archive':
                results.append(loaded)
        except (SectionDataError, OSError):
            continue
    return sorted(results, key=lambda r: (r["started_timestamp"], r["result_id"], r["filename"]), reverse=True)


def build_section(result, depth_mm, include_magnets=True, include_yoke=True):
    """Return the exact parts intersected by the constant-Y plane in mm.

    Each output body holds a list of polygon/circle/arc_support primitives to
    union in Fusion. End faces are included; an endpoint tolerance of 1e-8 mm
    only handles floating-point input roundoff. Gaps are not bridged. A section
    that intersects no selected part raises SectionDataError before CAD edits.
    """
    result = _object(result, "読み込んだ結果")
    depth = _number(depth_mm, "断面のY位置 [mm]")
    if type(include_magnets) is not bool or type(include_yoke) is not bool:
        raise SectionDataError("磁石・ヨークの選択は真偽値で指定してください。")
    if not include_magnets and not include_yoke:
        raise SectionDataError("磁石またはヨークを選択してください。")
    project = _object(result.get("project"), "最適化結果の形状")
    sections = _body_sections(project)
    intervals = [leaf["y_interval_mm"] for body in sections for leaf in body["sections"]]
    depth_bounds = [min(pair[0] for pair in intervals), max(pair[1] for pair in intervals)]
    bodies = []
    endpoints = []
    omitted = []
    for body in sections:
        selected = include_magnets if body["role"] == "magnet" else include_yoke
        if not selected:
            continue
        primitives = []
        for leaf in body["sections"]:
            lo, hi = leaf["y_interval_mm"]
            if lo-DEPTH_TOLERANCE_MM <= depth <= hi+DEPTH_TOLERANCE_MM:
                primitives.append(copy.deepcopy(leaf["primitive"]))
                if abs(depth-lo) <= DEPTH_TOLERANCE_MM or abs(depth-hi) <= DEPTH_TOLERANCE_MM:
                    endpoints.append(body["id"])
        if primitives:
            bodies.append({"id": body["id"], "name": body["name"], "role": body["role"], "primitives": primitives})
        else:
            omitted.append(body["id"])
    if not bodies:
        raise SectionDataError(
            f"Y={depth:g} mmでは選択した部品と交差しません。"
            f"全体の奥行範囲は {depth_bounds[0]:g}〜{depth_bounds[1]:g} mmです。分割間の隙間も確認してください。"
        )
    warnings = []
    if result.get('result_verification') == 'unverified_geometry':
        warnings.append('GUI出力JSONの形状です。自動保存結果との一致は未確認で、計算日時・磁場指標・最適化の終了状態は不明です。')
    if endpoints:
        warnings.append("断面が部品の端面に一致するため、端面の形状を含めています（許容差1e-8 mm）。")
    if result.get("optimization_status") == "iteration_limit":
        warnings.append("反復上限で終了した最適化の保存形状です。最適化収束は認定されていません。")
    elif result.get("optimization_status") == "not_converged":
        warnings.append("最適化収束が認定されていない保存結果です。終了状態を確認してください。")
    if result.get("archive", {}).get("mean_constraint_passed") is False:
        warnings.append("保存結果では平均磁束密度の制約が未達です。")
    return {
        "depth_mm": depth, "units": "mm", "bodies": bodies, "warnings": warnings,
        "depth_bounds_mm": depth_bounds, "body_count": len(bodies),
        "magnet_count": sum(body["role"] == "magnet" for body in bodies),
        "yoke_count": sum(body["role"] == "yoke" for body in bodies),
        "primitive_count": sum(len(body["primitives"]) for body in bodies),
        "omitted_body_ids": omitted, "endpoint_body_ids": sorted(set(endpoints)),
        "source": {key: copy.deepcopy(result.get(key)) for key in (
            "path", "filename", "file_sha256", "project_digest", "result_id", "name",
            "started_at", "started_at_jst", "optimization_status", "metrics",
            "input_format", "result_verification", "archive_match",
        )},
    }
