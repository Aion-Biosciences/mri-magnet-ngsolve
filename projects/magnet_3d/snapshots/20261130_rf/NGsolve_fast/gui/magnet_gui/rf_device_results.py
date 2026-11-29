"""Data-only accepted RF-device reports and portable archive verification."""
from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path
import re

from .rf_results import digest, encoded, source_matches
from .rf_schema import normalize_design

FORMAT = 'magnet-rf-device-result/1.0'
RESULT_PATH = 'output/rf_device/result.json'
MAX_REPORT_BYTES = 16*1024**2
ID = re.compile(r'rfresult_[a-f0-9]{64}')


def _finite_number(value, *, positive=False):
    return (not isinstance(value, bool) and isinstance(value, (float, int))
            and math.isfinite(value) and (value > 0 if positive else True))


def _impedance_pair(value):
    if isinstance(value, dict) and set(value) == {'real', 'imag'}:
        value = [value['real'], value['imag']]
    if (not isinstance(value, list) or len(value) != 2
            or not all(_finite_number(x) for x in value) or value[0] <= 0):
        raise ValueError('RF場の受動インピーダンスが不正です。')
    return value


def _accepted_em(em):
    """Recheck numerical evidence on import; an ``accepted`` flag is insufficient."""
    if not isinstance(em, dict) or em.get('accepted') is not True:
        raise ValueError('未受理のRF場を計算結果として表示できません。')
    for key, limit in (('true_relative_residual', 1e-8), ('power_balance_relative', 1e-4)):
        number = em.get(key)
        if not _finite_number(number) or not 0 <= number <= limit:
            raise ValueError('RF場の残差・電力収支が受入基準を満たしていません。')
    if em.get('field_normalization') != '1 A rms terminal current':
        raise ValueError('RF場の電流規格化が未対応です。')
    frequency, impedance = em.get('frequency_hz'), _impedance_pair(em.get('impedance_ohm'))
    if not _finite_number(frequency, positive=True):
        raise ValueError('RF場の周波数・受動インピーダンスが不正です。')
    dielectric = em.get('dielectric', {})
    if not isinstance(dielectric, dict) or dielectric.get('accepted') is not True:
        raise ValueError('誘電場の検証が完了していません。')
    for key, limit in (('relative_residual', 1e-8), ('power_balance_relative', 1e-6),
                       ('floating_charge_balance_relative', 1e-7), ('quadrature_refinement_relative', 1e-5)):
        number = dielectric.get(key)
        if not _finite_number(number) or not 0 <= number <= limit:
            raise ValueError('誘電場の残差・電力・電荷保存・積分収束が受入基準を満たしていません。')
    if dielectric.get('frequency_hz') != frequency:
        raise ValueError('磁場と誘電場の周波数が一致しません。')
    return frequency, impedance


def _accepted_sweep(value):
    target_frequency, _ = _accepted_em(value.get('em'))
    reports = value.get('frequency_reports')
    if (not isinstance(reports, list) or len(reports) < 3
            or isinstance(value.get('frequency_solutions'), bool)
            or value.get('frequency_solutions') != len(reports)):
        raise ValueError('RF周波数掃引の受理済み場が不足しています。')
    by_frequency = {}
    for report in reports:
        frequency, impedance = _accepted_em(report)
        if frequency in by_frequency:
            raise ValueError('RF周波数掃引に重複した場があります。')
        by_frequency[frequency] = report
    if (by_frequency.get(target_frequency) != value['em']
            or not min(by_frequency) < target_frequency < max(by_frequency)):
        raise ValueError('RF中心場と周波数掃引の保存場が一致しません。')
    circuit = value.get('circuit', {})
    if not isinstance(circuit, dict) or not isinstance(circuit.get('samples'), dict):
        raise ValueError('受理済みRF場に対応する回路標本がありません。')
    samples = circuit['samples']
    frequencies, impedances = samples.get('frequencies_hz'), samples.get('winding_impedance_ohm')
    if (circuit.get('target_frequency_hz') != target_frequency or not isinstance(frequencies, list)
            or not all(_finite_number(f, positive=True) for f in frequencies)
            or len(frequencies) != len(by_frequency) or set(frequencies) != set(by_frequency)
            or not isinstance(impedances, list) or len(impedances) != len(frequencies)):
        raise ValueError('回路の周波数標本と受理済みRF場が一致しません。')
    if any(_impedance_pair(pair) != _impedance_pair(by_frequency[f]['impedance_ohm']) for f, pair in zip(frequencies, impedances)):
        raise ValueError('回路のインピーダンス標本と受理済みRF場が一致しません。')


def seal(payload):
    value = copy.deepcopy(payload)
    value.pop('id', None)
    value['format'] = FORMAT
    value['id'] = 'rfresult_'+digest(value)
    return validate(value)


def validate(value, source=None):
    if not isinstance(value, dict) or value.get('format') != FORMAT or len(encoded(value)) > MAX_REPORT_BYTES:
        raise ValueError('RF計算結果の形式・容量が不正です。')
    payload = {k:v for k,v in value.items() if k!='id'}
    if not ID.fullmatch(str(value.get('id'))) or value['id'] != 'rfresult_'+digest(payload):
        raise ValueError('RF計算結果のハッシュが一致しません。')
    design = value.get('design')
    from .rf_schema import ACCELERATION_DEFAULT_FIELDS
    comparable = normalize_design(design)
    for key in ('max_wall_seconds', *ACCELERATION_DEFAULT_FIELDS):
        if key not in design.get('numerics', {}):
            comparable['numerics'].pop(key, None)
    if comparable != design or not source_matches(design.get('source_dc'), value.get('source_dc')):
        raise ValueError('RF計算結果とRF条件の参照が不一致です。')
    if source is not None and not source_matches(source, value['source_dc']):
        raise ValueError('RF計算結果は別の静磁場に対応しています。')
    _accepted_sweep(value)
    if value.get('design_id') != 'rfdesign_'+digest(design):
        raise ValueError('RF結果の条件IDが一致しません。')
    if not isinstance(value.get('verification'), dict) or value['verification'].get('measurement') != 'not_verified':
        raise ValueError('第3章の結果は測定による検証済み値ではありません。')
    files = value.get('files')
    if not isinstance(files, dict) or not files:
        raise ValueError('RF場の保存目録がありません。')
    required={'field_preview.json','roi_samples.npz','plane_samples.npz','native/metadata.json',
              'native/mesh.native.json','native/solution.sol','native/eqs_potential.sol'}
    if design['coil']['kind']=='litz': required.update(('native/template.sol','native/recovered_potential.sol'))
    if not {'output/rf_device/'+name for name in required} <= set(files):
        raise ValueError('RF場・ROI積分・ネイティブ解の必須保存データが不足しています。')
    for name, item in files.items():
        if (not isinstance(name,str) or not re.fullmatch(r'output/rf_device/[A-Za-z0-9_./-]+',name)
                or '..' in name.split('/') or name==RESULT_PATH or not isinstance(item,dict)
                or not isinstance(item.get('bytes'),int) or not 0 <= item['bytes'] <= 512*1024**2
                or not re.fullmatch('[a-f0-9]{64}',str(item.get('sha256')))):
            raise ValueError('RF場の保存ファイル参照が不正です。')
    return copy.deepcopy(value)


def load(run, source=None):
    from .result_bundle import read_json, sha_file
    run = Path(run).resolve()
    path = run/RESULT_PATH
    if path.is_symlink() or not path.resolve().is_relative_to(run) or path.stat().st_size > MAX_REPORT_BYTES:
        raise ValueError('RF計算結果が容量上限を超えています。')
    result = validate(read_json(path), source)
    for name, item in result['files'].items():
        target = run/name
        if (target.is_symlink() or not target.resolve().is_relative_to(run) or not target.is_file()
                or target.stat().st_size != item['bytes'] or sha_file(target)!=item['sha256']):
            raise ValueError('RF場の保存ハッシュが一致しません: '+name)
    return result


def validate_bundle(bundle, read_bytes):
    files = bundle.get('files', {})
    section = bundle.get('rf_simulation')
    if section is None and not any(name.startswith('output/rf_device/') for name in files):
        return None
    if not isinstance(section,dict) or section.get('path') != RESULT_PATH or RESULT_PATH not in files:
        raise ValueError('RF計算結果の内包目録が不正です。')
    item = files[RESULT_PATH]
    if not 0 < item['bytes'] <= MAX_REPORT_BYTES:
        raise ValueError('内包RF計算結果の容量が不正です。')
    raw = read_bytes(RESULT_PATH)
    if len(raw)!=item['bytes'] or hashlib.sha256(raw).hexdigest()!=item['sha256']:
        raise ValueError('内包RF結果のハッシュが一致しません。')
    value = validate(json.loads(raw, parse_constant=lambda v: (_ for _ in ()).throw(ValueError(v))))
    if value['id'] != section.get('id'):
        raise ValueError('内包RF結果のIDが一致しません。')
    from .rf_results import validate_record
    if 'output/rf_design.json' not in files:
        raise ValueError('RF計算に対応する条件スナップショットがありません。')
    design_record = validate_record(json.loads(read_bytes('output/rf_design.json')))
    if (value['design_id'] != design_record['id'] or value['design'] != design_record['design']
            or not source_matches(value['source_dc'],design_record['source_dc'])):
        raise ValueError('内包RF条件と計算結果のスナップショットが一致しません。')
    source = value['source_dc']
    for name,key in (('output/project.json','project_sha256'),('output/field_manifest.json','field_manifest_sha256')):
        if source[key]!=files[name]['sha256']:
            raise ValueError('内包RF計算と静磁場が対応していません。')
    for name,item in value['files'].items():
        if files.get(name)!=item:
            raise ValueError('内包RF場の目録が一致しません。')
    if set(name for name in files if name.startswith('output/rf_device/')) != set(value['files'])|{RESULT_PATH}:
        raise ValueError('RF目録に未登録の場データがあります。')
    return value
