"""Data-only RF design records. No field deserialization or solver imports."""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

FORMAT = 'magnet-rf-design-record/1.0'
SECTION_FORMAT = 'magnet-rf-result-section/1.0'
MODEL_VERSION = 'rf-preparation/1.0'
DESIGN_ID = re.compile(r'rfdesign_[a-f0-9]{64}')
MAX_RECORD_BYTES = 4 * 1024**2
SOURCE_HASHES = ('project_sha256', 'field_manifest_sha256', 'field_signature',
                 'geometry_sha256', 'material_sha256', 'roi_sha256')


def utc():
    return datetime.now(timezone.utc).isoformat()


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(',', ':')).encode('utf-8')


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def source_matches(left, right):
    """Result ID aliases may differ after portable import; physical hashes cannot."""
    return (isinstance(left, dict) and isinstance(right, dict) and
            all(isinstance(left.get(key), str) and left[key] == right.get(key)
                for key in SOURCE_HASHES))


def fingerprints(project, metadata, case, project_sha, manifest_sha):
    return dict(project_sha256=project_sha, field_manifest_sha256=manifest_sha,
        field_signature=digest(dict(project_sha256=project_sha, field_manifest_sha256=manifest_sha)),
        geometry_sha256=digest([body.get('geometry') for body in project.get('bodies', [])]),
        material_sha256=digest(dict(materials=project.get('materials'),
            magnetization=[body.get('magnetization') for body in project.get('bodies', [])],
            native_case=case, native_metadata=metadata)), roi_sha256=digest(project.get('roi')))


def validate_bundle_section(bundle, read_bytes, *, project=None, metadata=None, case=None):
    """Validate optional RF payload without ever importing/executing bundled code."""
    files = bundle.get('files', {})
    section = bundle.get('rf')
    if section is None and 'output/rf_design.json' not in files and not bundle.get('rf_design_id'):
        return None
    if (not isinstance(section, dict) or section.get('format') != SECTION_FORMAT or
            section.get('design_path') != 'output/rf_design.json' or
            section.get('status') != 'conditions_only' or section.get('new_FEM_solves') != 0 or
            'output/rf_design.json' not in files):
        raise ValueError('結果一式のRFセクションが不正です。')
    entry = files['output/rf_design.json']
    if not 0 < entry['bytes'] <= MAX_RECORD_BYTES:
        raise ValueError('RF条件の保存容量が上限を超えています。')
    payload = read_bytes('output/rf_design.json')
    if len(payload) != entry['bytes'] or hashlib.sha256(payload).hexdigest() != entry['sha256']:
        raise ValueError('RF条件の保存ハッシュが一致しません。')
    record = validate_record(json.loads(payload,
        parse_constant=lambda v: (_ for _ in ()).throw(ValueError('Nonfinite JSON: '+v))))
    if section.get('design_id') != record['id'] or bundle.get('rf_design_id') != record['id']:
        raise ValueError('RF条件と結果一式のIDが一致しません。')
    source = record['source_dc']
    project_sha = files['output/project.json']['sha256']
    manifest_sha = files['output/field_manifest.json']['sha256']
    expected = dict(project_sha256=project_sha, field_manifest_sha256=manifest_sha,
                    field_signature=digest(dict(project_sha256=project_sha, field_manifest_sha256=manifest_sha)))
    if any(source.get(key) != value for key, value in expected.items()):
        raise ValueError('RF条件は内包された静磁場に対応していません。')
    if project is not None and not source_matches(source, fingerprints(project, metadata, case, project_sha, manifest_sha)):
        raise ValueError('RF条件の形状・材料・ROI参照が内包静磁場と一致しません。')
    return record


def capabilities():
    return dict(stage=4, condition_editor=True, geometry_preview=True,
                reference_solver_available=True, reference_validation=True,
                prepare=True, solver_available=True, rf_single=True,
                rf_sweep=True, rf_optimize=True, vna_available=False,
                modes=['rf_single', 'rf_sweep', 'rf_optimize'],
                reason='複素RFの単一設計・周波数掃引・回路・NMR評価・SNR最適化に対応します。並列CPUとGPUを選択できます。VNAによる実測検証は未実施です。')


def make_record(design, geometry):
    from .rf_schema import normalize_design
    design = normalize_design(design)
    identifier = 'rfdesign_' + digest(design)
    return dict(format=FORMAT, id=identifier, created_at=utc(), digest=digest(design),
                design=design, source_dc=copy.deepcopy(design['source_dc']),
                model_version=MODEL_VERSION, geometry_summary=geometry.get('summary', {}),
                geometry_validation=geometry.get('validation', {}),
                verification=dict(numerical='not_run', model='geometry_only',
                                  measurement='not_verified'),
                results=dict(Qcoil=None, Qinternal=None, Qloaded=None, snr=None),
                new_FEM_solves=0)


def validate_record(record, source=None):
    from .rf_schema import ACCELERATION_DEFAULT_FIELDS, normalize_design
    if not isinstance(record, dict) or record.get('format') != FORMAT:
        raise ValueError('RF条件ファイルの形式が未対応です。')
    if len(encoded(record)) > MAX_RECORD_BYTES:
        raise ValueError('RF条件ファイルの容量上限を超えています。')
    design = record.get('design')
    if (not isinstance(design, dict) or not DESIGN_ID.fullmatch(str(record.get('id', ''))) or
            record.get('digest') != digest(design) or record['id'] != 'rfdesign_' + digest(design)):
        raise ValueError('RF条件のID・ハッシュが一致しません。')
    normalized = normalize_design(design)
    # Chapter-one additive metadata may be absent in an already signed record.
    # Verify its original digest first (above); never rewrite the stored design.
    # Only these specifically introduced default fields may be filled on load.
    comparable = copy.deepcopy(normalized)
    for key in ('measurement_reference', 'storage'):
        if key not in design:
            comparable.pop(key, None)
    if 'filter_reference' not in design.get('receiver', {}):
        comparable['receiver'].pop('filter_reference', None)
    for key in ('external_coupling_beta', 'capacitor_temperature_K', 'lead_resistance_ohm', 'lead_inductance_H'):
        if key not in design.get('circuit', {}):
            comparable['circuit'].pop(key, None)
    for key in ('allow_assumed_materials','maxh_m','conductor_maxh_m','body_maxh_m','observation_maxh_m','domain_padding_m','max_complex_dofs','max_wall_seconds',*ACCELERATION_DEFAULT_FIELDS):
        if key not in design.get('numerics', {}):
            comparable['numerics'].pop(key, None)
    for name, material in design.get('materials', {}).items():
        for key in ('magnetic_loss_model', 'dielectric_loss_model'):
            if key not in material:
                comparable['materials'][name].pop(key, None)
    if comparable != design:
        raise ValueError('RF条件は正規化されたSI形式で保存してください。')
    if not source_matches(record.get('source_dc'), design.get('source_dc')):
        raise ValueError('RF条件の静磁場参照が一致しません。')
    if source is not None and not source_matches(record['source_dc'], source):
        raise ValueError('RF条件は別の静磁場結果に紐づいています。')
    if (record.get('new_FEM_solves') != 0 or
            record.get('verification') != dict(numerical='not_run', model='geometry_only', measurement='not_verified') or
            record.get('results') != dict(Qcoil=None, Qinternal=None, Qloaded=None, snr=None)):
        raise ValueError('第1章のRF条件に未計算のRF結果を含めることはできません。')
    return copy.deepcopy(record)


def read_record(path, source=None):
    path = Path(path)
    if path.stat().st_size > MAX_RECORD_BYTES:
        raise ValueError('RF条件ファイルの容量上限を超えています。')
    value = json.loads(path.read_text(encoding='utf-8'),
                       parse_constant=lambda v: (_ for _ in ()).throw(ValueError('Nonfinite JSON: ' + v)))
    return validate_record(value, source)
