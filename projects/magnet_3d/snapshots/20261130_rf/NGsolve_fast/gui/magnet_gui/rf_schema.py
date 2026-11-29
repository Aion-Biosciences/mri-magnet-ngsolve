"""Versioned SI-only RF design contract. No FEM/native solver imports."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re

from .rf_materials import default_materials, catalogs

FORMAT = 'magnet-rf-design/1.0'
MODEL_VERSION = 'rf-design-stage1/1.0'
DEFAULT_DEVICE_MAX_WALL_SECONDS = 7200.
# Additive execution controls may be absent in signed Chapter-three results.
# Validators verify the stored digest before excluding these default additions.
ACCELERATION_DEFAULT_FIELDS = ('linear_backend', 'fallback_backend', 'linear_ordering',
                               'reuse_eqs_order', 'max_gpu_memory_gib')
HASH = re.compile(r'^[a-f0-9]{64}$')
PARAMETERS = {
    'coil.center_xy_m.0': ('continuous', -5., 5.),
    'coil.center_xy_m.1': ('continuous', -5., 5.),
    'coil.inner_diameter_m': ('continuous', .0001, 1.),
    'coil.turns': ('integer', 1, 40),
    'coil.gap_m': ('continuous', 0., .1),
    'coil.lift_m': ('continuous', 0., 1.),
    'pcb.trace_width_m': ('continuous', .00001, .05),
    'pcb.nominal_oz': ('integer', 1, 4),
    'pcb.layers': ('integer', 1, 4),
    'litz.strands': ('integer', 20, 100),
    'coatings.additional_cu.thickness_m': ('continuous', 0., .002),
}
CATALOG_PARAMETERS = {
    'coil.kind': ('pcb', 'litz'),
    'pcb.connection': ('series', 'parallel'),
    'litz.product_id': tuple(f'unconfirmed_40um_{n}' for n in (20, 40, 60, 80, 100)),
    'coatings.additional_cu.target': ('none', 'magnets', 'yoke', 'both'),
    'coatings.additional_cu.coverage': ('all', 'top'),
}
MATERIAL_RANGES = {'conductivity_S_m': (0., 1e9), 'mu_r_real': (1e-6, 1e7),
                   'mu_r_loss': (0., 1e7), 'epsilon_r': (1e-6, 1e7), 'loss_tangent': (0., 1e4)}


def _default_parameters():
    defaults = {'coil.center_xy_m.0': (-.005, .005), 'coil.center_xy_m.1': (-.005, .005),
                'coil.inner_diameter_m': (.005, .03), 'coil.turns': (1, 10),
                'coil.gap_m': (.0001, .002), 'coil.lift_m': (0., .01),
                'pcb.trace_width_m': (.0001, .002),
                'coatings.additional_cu.thickness_m': (0., .0002)}
    result = []
    for path, (kind, lower, upper) in PARAMETERS.items():
        lower, upper = defaults.get(path, (lower, upper))
        result.append(dict(path=path, enabled=False, kind=kind, lower=lower, upper=upper))
    result.extend(dict(path=path, enabled=False, kind='catalog', choices=list(choices))
                  for path, choices in CATALOG_PARAMETERS.items())
    return result


def _number(value, name, lower=None, upper=None, nullable=False, integer=False):
    if nullable and value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{name}: 有限の数値が必要です。')
    if lower is not None and value < lower or upper is not None and value > upper:
        raise ValueError(f'{name}: {lower}〜{upper} の範囲で指定してください。')
    if integer and value != int(value):
        raise ValueError(f'{name}: 整数が必要です。')
    return int(value) if integer else float(value)


def _text(value, name, maximum=256):
    if not isinstance(value, str) or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise ValueError(f'{name}: {maximum}文字以下の文字列が必要です。')
    return value.strip()


def device_wall_time_seconds(design):
    """Validated device-only wall time; old signed designs receive a default."""
    if not isinstance(design, dict) or not isinstance(design.get('numerics', {}), dict):
        raise ValueError('RF数値条件が必要です。')
    return _number(design.get('numerics', {}).get('max_wall_seconds', DEFAULT_DEVICE_MAX_WALL_SECONDS),
                   'RF単発評価の時間上限 [s]', 60., 86400.)


def _choice(value, options, name):
    if not isinstance(value, str) or value not in options:
        raise ValueError(f'{name}: '+ ' / '.join(options)+' を指定してください。')
    return value


def _object(value, allowed, name):
    if not isinstance(value, dict):
        raise ValueError(f'{name}: オブジェクトが必要です。')
    unknown = set(value)-set(allowed)
    if unknown:
        raise ValueError(f'{name}: 未対応の項目 '+', '.join(sorted(map(str, unknown))))
    return value


def _merge(default, supplied, name='RF条件'):
    _object(supplied, default, name)
    result = copy.deepcopy(default)
    for key, value in supplied.items():
        if isinstance(default[key], dict):
            result[key] = _merge(default[key], value, name+'.'+key)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _base_design():
    return dict(format=FORMAT, label='RFコイル設計', source_dc={},
                coil=dict(kind='pcb', center_xy_m=[0., 0.], inner_diameter_m=.01, turns=3,
                          gap_m=.0005, clearance_m=.001, lift_m=0., lead_length_m=.003,
                          bridge_clearance_m=.0003),
                pcb=dict(layers=1, nominal_oz=1, copper_thickness_m=35e-6,
                         layer_copper_thickness_m=None, trace_width_m=.0005,
                         layer_spacing_m=.0003, connection='series', substrate_thickness_m=.0008,
                         substrate_margin_m=.001, via_diameter_m=.0003, stack_id='custom_fr4',
                         return_type='insulated_bridge'),
                litz=dict(product_id='unconfirmed_40um_60', bare_diameter_m=40e-6,
                          insulated_diameter_m=46e-6, strands=60, bundle_diameter_m=.00045,
                          twist_pitch_m=None, twist_structure='unknown', termination='all_strands',
                          min_bend_radius_m=.001),
                coatings=dict(magnet_layers=[dict(material_id='Cu', thickness_m=None, status='unknown'),
                                              dict(material_id='Ni', thickness_m=None, status='unknown')],
                              yoke_layers=[dict(material_id='Ni', thickness_m=None, status='unknown')],
                              additional_cu=dict(target='none', thickness_m=0., coverage='all'),
                              contact='unknown', contact_resistance_ohm=None),
                materials=default_materials(),
                circuit=dict(tuning_capacitance_F=None, capacitor_esr_ohm=None, capacitor_esl_H=None,
                             matching='ideal', external_coupling='unspecified', external_coupling_beta=None,
                             capacitor_temperature_K=298.15, lead_resistance_ohm=0., lead_inductance_H=0.),
                receiver=dict(nucleus='1H_water', sample='water_fills_ROI', temperature_K=298.15,
                              coil_temperature_K=298.15, half_bandwidth_hz=10000.,
                              receive_bandwidth_hz=20000., nf_db=1., excitation='ideal_90',
                              observation='terminal_t0', observation_time_s=None, window_s=None,
                              filter_reference=None),
                measurement_reference=dict(measurement_id=None, touchstone_ref=None,
                                           calibration_ref=None, identified_material_model_version=None),
                storage=dict(full_field_frequencies_hz=[], complex_dofs_a=None, complex_dofs_v=None,
                             vector_grid_points=None, save_vector_fields=['B1'], mesh_bytes=None,
                             other_bytes=None, include_source_dc=True),
                numerics=dict(backend='cpu', profile='local', worker_threads=1, blas_threads=1,
                              linear_backend='umfpack', fallback_backend=None, linear_ordering='metis',
                              reuse_eqs_order=True, max_gpu_memory_gib=24.,
                              frequency_hz=None, frequencies_hz=[], order=2,
                              relative_tolerance=1e-8, formulation='A-v', max_memory_gib=24.,
                              allow_assumed_materials=False, maxh_m=None, conductor_maxh_m=None,
                              body_maxh_m=None, observation_maxh_m=None, domain_padding_m=None, max_complex_dofs=160000,
                              max_wall_seconds=DEFAULT_DEVICE_MAX_WALL_SECONDS),
                optimization=dict(objective='snr_terminal', max_evaluations=50, max_seconds=3600.,
                                  parameters=_default_parameters(),
                                  constraints=dict(min_clearance_m=.001, max_outer_diameter_m=None,
                                                   band_response_drop_db=None)))


def default_design(project, source_dc):
    result = _base_design()
    roi = project.get('roi', {})
    center, size = roi.get('center_mm', [0., 0., 0.]), roi.get('full_dimensions_mm', [10., 10., 3.])
    if isinstance(center, (list, tuple)) and len(center) == 3:
        result['coil']['center_xy_m'] = [float(center[i])*.001 for i in (0, 1)]
    if isinstance(size, (list, tuple)) and len(size) == 3:
        result['coil']['inner_diameter_m'] = max(.001, float(max(size[:2]))*.001)
    result['source_dc'] = copy.deepcopy(source_dc)
    for item in result['optimization']['parameters']:
        if item['path'].startswith('coil.center_xy_m.'):
            center_value = result['coil']['center_xy_m'][int(item['path'][-1])]
            item.update(lower=max(-5., center_value-.005), upper=min(5., center_value+.005))
    return normalize_design(result, source_dc)


def _source(value):
    if not isinstance(value, dict):
        raise ValueError('source_dc はオブジェクトが必要です。')
    if len(value) > 32:
        raise ValueError('source_dc の項目数が多すぎます。')
    # The service determines the authoritative signature. This layer only checks
    # shape and hash syntax, never certifies a client-provided source as trusted.
    result = copy.deepcopy(value)
    for key, item in result.items():
        _text(key, 'source_dc 項目名', 80)
        if key.endswith('sha256') or key == 'field_signature':
            if not isinstance(item, str) or not HASH.fullmatch(item):
                raise ValueError('source_dc.'+key+': SHA256が不正です。')
        elif item is not None:
            _text(item, 'source_dc.'+key, 512)
    return result


def normalize_design(design, source_dc=None):
    """Return canonical SI data; unknown material properties stay explicitly null.

    No geometry, solver, measured accuracy, or source authenticity is certified.
    The backend must supply source_dc after verifying the saved field manifest.
    """
    if not isinstance(design, dict):
        raise ValueError('RF条件はオブジェクトが必要です。')
    source = _source(design.get('source_dc', {}))
    clean = copy.deepcopy(design)
    clean.pop('source_dc', None)
    result = _merge(_base_design(), clean)
    if result['format'] != FORMAT:
        raise ValueError('未対応のRF条件形式です。')
    result['label'] = _text(result['label'], 'RF条件名', 160)
    if source_dc is not None:
        authoritative = _source(source_dc)
        if source.get('field_signature') and source['field_signature'] != authoritative.get('field_signature'):
            raise ValueError('RF条件の参照静磁場が選択結果と一致しません。')
        source = authoritative
    result['source_dc'] = source
    c = result['coil']
    _choice(c['kind'], ('pcb', 'litz'), 'コイル方式')
    if not isinstance(c['center_xy_m'], (list, tuple)) or len(c['center_xy_m']) != 2:
        raise ValueError('コイル中心XYは2個の値が必要です。')
    c['center_xy_m'] = [_number(v, 'コイル中心 [m]', -5, 5) for v in c['center_xy_m']]
    for key, lower, upper in (('inner_diameter_m', .0001, 1.), ('gap_m', 0., .1),
                              ('clearance_m', .001, 1.), ('lift_m', 0., 1.),
                              ('lead_length_m', .0001, .2), ('bridge_clearance_m', .00001, .05)):
        c[key] = _number(c[key], 'coil.'+key, lower, upper)
    c['turns'] = _number(c['turns'], '巻数', 1, 40, integer=True)
    p = result['pcb']
    p['layers'] = _number(p['layers'], 'PCB層数', 1, 4, integer=True)
    p['nominal_oz'] = _number(p['nominal_oz'], '公称銅箔oz', 1, 4, integer=True)
    for key, lower, upper in (('copper_thickness_m', 1e-6, .001), ('trace_width_m', 1e-5, .05),
                              ('layer_spacing_m', 1e-5, .02), ('substrate_thickness_m', 1e-5, .02),
                              ('substrate_margin_m', 0., .1), ('via_diameter_m', 1e-5, .01)):
        p[key] = _number(p[key], 'pcb.'+key, lower, upper)
    _choice(p['connection'], ('series', 'parallel'), 'PCB接続')
    _choice(p['return_type'], ('insulated_bridge',), 'PCB戻り配線')
    p['stack_id'] = _text(p['stack_id'], '積層仕様ID', 160)
    if p['layer_copper_thickness_m'] is not None:
        values = p['layer_copper_thickness_m']
        if not isinstance(values, (list, tuple)) or len(values) != p['layers']:
            raise ValueError('各層の完成銅厚は層数と同じ個数で指定してください。')
        p['layer_copper_thickness_m'] = [_number(x, '各層完成銅厚 [m]', 1e-6, .001) for x in values]
    l = result['litz']
    for key in ('product_id', 'twist_structure'):
        l[key] = _text(l[key], 'litz.'+key, 160)
    l['bare_diameter_m'] = _number(l['bare_diameter_m'], '素線裸銅径 [m]', 39.999e-6, 40.001e-6)
    l['insulated_diameter_m'] = _number(l['insulated_diameter_m'], '素線被覆径 [m]', l['bare_diameter_m'], .0002)
    l['strands'] = _number(l['strands'], '素線数', 20, 100, integer=True)
    l['bundle_diameter_m'] = _number(l['bundle_diameter_m'], '束外径 [m]', .0001, .02)
    if l['bundle_diameter_m']**2 < l['strands']*l['insulated_diameter_m']**2:
        raise ValueError('束外径内に指定された被覆素線の断面積が入りません。')
    l['twist_pitch_m'] = _number(l['twist_pitch_m'], '撚りピッチ [m]', .0001, 1., nullable=True)
    l['min_bend_radius_m'] = _number(l['min_bend_radius_m'], '最小曲げ半径 [m]', .00001, .1)
    _choice(l['termination'], ('all_strands', 'unconfirmed'), 'リッツ端末')
    coatings = result['coatings']
    for key in ('magnet_layers', 'yoke_layers'):
        layers = coatings[key]
        if not isinstance(layers, list) or not 0 <= len(layers) <= 8:
            raise ValueError('めっき層は0〜8層の配列で指定してください。')
        normalized = []
        for layer in layers:
            _object(layer, ('material_id', 'thickness_m', 'status'), 'めっき層')
            material = _choice(layer.get('material_id'), ('Cu', 'Ni'), 'めっき材質')
            thickness = _number(layer.get('thickness_m'), 'めっき厚 [m]', 0., .002, nullable=True)
            status = _choice(layer.get('status', 'unknown'), ('unknown', 'assumed', 'documented', 'measured'), 'めっき情報')
            if thickness is None and status in ('documented', 'measured'):
                raise ValueError('確認済みのめっき厚には数値が必要です。')
            normalized.append(dict(material_id=material, thickness_m=thickness, status=status))
        coatings[key] = normalized
    a = coatings['additional_cu']
    _choice(a['target'], ('none', 'magnets', 'yoke', 'both'), '追加Cu対象')
    _choice(a['coverage'], ('all', 'top'), '追加Cu被覆範囲')
    a['thickness_m'] = _number(a['thickness_m'], '追加Cu厚 [m]', 0., .002)
    if a['target'] == 'none' and a['thickness_m'] != 0:
        raise ValueError('追加Cu対象なしの場合、追加厚は0にしてください。')
    _choice(coatings['contact'], ('unknown', 'insulated', 'conductive'), '部品間接触')
    coatings['contact_resistance_ohm'] = _number(coatings['contact_resistance_ohm'], '接触抵抗 [Ω]', 0, 1e12, nullable=True)
    for name, material in result['materials'].items():
        _choice(material['magnetic_loss_model'], ('unspecified', 'intrinsic', 'effective'), name+'磁気損失の定義')
        _choice(material['dielectric_loss_model'], ('unspecified', 'polarization_only', 'effective'), name+'誘電損失の定義')
        _choice(material['status'], ('unknown', 'assumed', 'documented', 'measured'), name+'情報')
        material['source'] = _text(material['source'], name+'出典', 1024)
        for key, lo, hi in (('conductivity_S_m', 0., 1e9), ('mu_r_real', 1e-6, 1e7),
                            ('mu_r_loss', 0., 1e7), ('epsilon_r', 1e-6, 1e7),
                            ('loss_tangent', 0., 1e4), ('frequency_hz', 1., 1e12),
                            ('bias_A_m', 0., 1e10)):
            material[key] = _number(material[key], name+'.'+key, lo, hi, nullable=True)
        material['temperature_K'] = _number(material['temperature_K'], name+'温度 [K]', 1, 1000)
        if material['status'] in ('documented', 'measured') and not material['source']:
            raise ValueError(name+'には物性値の出典が必要です。')
        for key, bounds in material['uncertainty'].items():
            if bounds is None:
                continue
            if not isinstance(bounds, (list, tuple)) or len(bounds) != 2:
                raise ValueError(name+'.uncertainty.'+key+': 下限・上限の2個の値が必要です。')
            lo, hi = MATERIAL_RANGES[key]
            bounds = [_number(x, name+'.uncertainty.'+key, lo, hi) for x in bounds]
            if bounds[0] > bounds[1]:
                raise ValueError(name+'.uncertainty.'+key+': 下限が上限より大きくなっています。')
            if material[key] is not None and not bounds[0] <= material[key] <= bounds[1]:
                raise ValueError(name+'.'+key+': 公称値が不確実性の範囲外です。')
            material['uncertainty'][key] = bounds
        _choice(material['interpolation'], ('none', 'linear', 'log_frequency'), name+'補間規約')
        _choice(material['extrapolation'], ('reject', 'hold'), name+'外挿規約')
        if not isinstance(material['samples'], list) or len(material['samples']) > 512:
            raise ValueError(name+'の物性標本は512点以内で指定してください。')
        sample_keys = ('frequency_hz', 'bias_A_m', 'temperature_K', *MATERIAL_RANGES)
        normalized_samples, sample_locations = [], set()
        for sample in material['samples']:
            _object(sample, sample_keys, name+'物性標本')
            row = dict(frequency_hz=_number(sample.get('frequency_hz'), name+'標本周波数', 1., 1e12),
                       bias_A_m=_number(sample.get('bias_A_m'), name+'標本DCバイアス', 0., 1e10),
                       temperature_K=_number(sample.get('temperature_K'), name+'標本温度', 1., 1000.))
            location = (row['frequency_hz'], row['bias_A_m'], row['temperature_K'])
            if location in sample_locations:
                raise ValueError(name+': 同じ周波数・バイアス・温度の物性標本が重複しています。')
            sample_locations.add(location)
            for key, (lo, hi) in MATERIAL_RANGES.items():
                row[key] = _number(sample.get(key), name+'標本.'+key, lo, hi, nullable=True)
            if all(row[key] is None for key in MATERIAL_RANGES):
                raise ValueError(name+': 物性標本には少なくとも1個の物性値が必要です。')
            normalized_samples.append(row)
        material['samples'] = sorted(normalized_samples, key=lambda x: (x['frequency_hz'], x['bias_A_m'], x['temperature_K']))
    ci = result['circuit']
    for key, lo, hi in (('tuning_capacitance_F', 1e-15, 1.), ('capacitor_esr_ohm', 0., 1e9),
                        ('capacitor_esl_H', 0., 1.)):
        ci[key] = _number(ci[key], key, lo, hi, nullable=True)
    _choice(ci['matching'], ('ideal', 'specified'), '整合モデル')
    _choice(ci['external_coupling'], ('unspecified', 'weak', 'critical'), '外部結合')
    ci['external_coupling_beta'] = _number(ci['external_coupling_beta'], '外部結合係数β', 0., 1e6, nullable=True)
    for key, lo, hi in (('capacitor_temperature_K', 1., 1000.), ('lead_resistance_ohm', 0., 1e9),
                        ('lead_inductance_H', 0., 1.)):
        ci[key] = _number(ci[key], key, lo, hi)
    r = result['receiver']
    for key, choices in (('nucleus', ('1H_water',)), ('sample', ('water_fills_ROI',)),
                         ('excitation', ('ideal_90',)), ('observation', ('terminal_t0', 'receiver_output'))):
        _choice(r[key], choices, 'receiver.'+key)
    for key, lo, hi in (('temperature_K', 250., 400.), ('coil_temperature_K', 1., 1000.),
                        ('half_bandwidth_hz', 1., 1e7), ('receive_bandwidth_hz', 1., 1e8), ('nf_db', 0., 30.)):
        r[key] = _number(r[key], 'receiver.'+key, lo, hi)
    r['observation_time_s'] = _number(r['observation_time_s'], '観測時刻 [s]', 0., 1e6, nullable=True)
    r['window_s'] = _number(r['window_s'], '観測窓 [s]', 1e-12, 1e6, nullable=True)
    if r['filter_reference'] is not None:
        r['filter_reference'] = _text(r['filter_reference'], '受信フィルタ定義の参照', 512)
        if not r['filter_reference']:
            r['filter_reference'] = None
    for key, value in result['measurement_reference'].items():
        if value is not None:
            result['measurement_reference'][key] = _text(value, '測定参照.'+key, 512) or None
    storage = result['storage']
    for key in ('complex_dofs_a', 'complex_dofs_v', 'vector_grid_points'):
        storage[key] = _number(storage[key], '保存見積り.'+key, 0, 10**10, nullable=True, integer=True)
    for key in ('mesh_bytes', 'other_bytes'):
        storage[key] = _number(storage[key], '保存見積り.'+key, 0, 2**53-1, nullable=True, integer=True)
    if storage['include_source_dc'] is not True:
        raise ValueError('RF結果一式には参照静磁場を内包してください。')
    fields = storage['save_vector_fields']
    if (not isinstance(fields, list) or len(fields) > 3 or
            any(not isinstance(x, str) or x not in ('B1', 'E', 'J') for x in fields) or
            len(set(fields)) != len(fields)):
        raise ValueError('保存する複素ベクトル場はB1/E/Jから重複なしで指定してください。')
    storage['save_vector_fields'] = sorted(fields)
    frequencies = storage['full_field_frequencies_hz']
    if not isinstance(frequencies, (list, tuple)) or len(frequencies) > 1001:
        raise ValueError('完全場の保存周波数は1001点以内で指定してください。')
    storage['full_field_frequencies_hz'] = sorted(set(_number(x, '完全場保存周波数 [Hz]', 1., 1e10) for x in frequencies))
    n = result['numerics']
    if not isinstance(n['allow_assumed_materials'], bool):
        raise ValueError('仮定材料の使用設定には真偽値が必要です。')
    _choice(n['backend'], ('cpu', 'gpu'), 'RFバックエンド')
    _choice(n['profile'], ('local', 'workstation'), '実行プロファイル')
    _choice(n['linear_backend'], ('umfpack', 'pardiso', 'cudss'), 'RF線形ソルバー')
    if n['fallback_backend'] is not None:
        _choice(n['fallback_backend'], ('umfpack', 'pardiso'), '代替CPUソルバー')
        if n['fallback_backend'] == n['linear_backend']:
            raise ValueError('代替ソルバーは選択したソルバーと別の種類にしてください。')
    _choice(n['linear_ordering'], ('minimum_degree', 'metis', 'parallel_metis'), '行列の並べ替え')
    if not isinstance(n['reuse_eqs_order'], bool):
        raise ValueError('受理済みEQS積分次数の再利用には真偽値が必要です。')
    n['max_gpu_memory_gib'] = _number(n['max_gpu_memory_gib'], 'GPUメモリ上限 [GiB]', 1., 192.)
    _choice(n['formulation'], ('A-v',), 'RF定式化')
    n['worker_threads'] = _number(n['worker_threads'], 'worker_threads', 1,
                                  1 if n['profile']=='local' else 32, integer=True)
    # NGSolve and its Pardiso wrapper share worker_threads; avoid nested BLAS pools.
    n['blas_threads'] = _number(n['blas_threads'], 'blas_threads', 1, 1, integer=True)
    n['order'] = _number(n['order'], 'RF次数', 1, 8, integer=True)
    n['frequency_hz'] = _number(n['frequency_hz'], '中心周波数 [Hz]', 1., 1e10, nullable=True)
    if not isinstance(n['frequencies_hz'], (list, tuple)) or len(n['frequencies_hz']) > 1001:
        raise ValueError('掃引周波数は1001点以内の配列で指定してください。')
    n['frequencies_hz'] = sorted(set(_number(x, '周波数 [Hz]', 1., 1e10) for x in n['frequencies_hz']))
    n['relative_tolerance'] = _number(n['relative_tolerance'], '相対許容誤差', 1e-14, .01)
    n['max_memory_gib'] = _number(n['max_memory_gib'], 'メモリ上限 [GiB]', 1., 512.)
    n['max_wall_seconds'] = device_wall_time_seconds(result)
    for key in ('maxh_m','conductor_maxh_m','body_maxh_m','observation_maxh_m','domain_padding_m'):
        n[key] = _number(n[key], key, 1e-8, 10., nullable=True)
    n['max_complex_dofs'] = _number(n['max_complex_dofs'], '複素自由度の上限', 1, 500000, integer=True)
    o = result['optimization']
    _choice(o['objective'], ('snr_terminal', 'snr_output', 'q_internal'), '最適化目的')
    o['max_evaluations'] = _number(o['max_evaluations'], '評価回数上限', 1, 10000, integer=True)
    o['max_seconds'] = _number(o['max_seconds'], '時間上限 [s]', 1., 604800.)
    if not isinstance(o['parameters'], list) or len(o['parameters']) > len(PARAMETERS)+len(CATALOG_PARAMETERS):
        raise ValueError('最適化パラメータの配列が不正です。')
    seen = set()
    for item in o['parameters']:
        _object(item, ('path', 'enabled', 'kind', 'lower', 'upper', 'choices'), '最適化パラメータ')
        path = item.get('path')
        if not isinstance(path, str) or path not in {*PARAMETERS, *CATALOG_PARAMETERS} or path in seen:
            raise ValueError('未対応または重複した最適化パラメータです。')
        seen.add(path)
        if not isinstance(item.get('enabled'), bool):
            raise ValueError('最適化の有効/無効には真偽値が必要です。')
        if path in CATALOG_PARAMETERS:
            _choice(item.get('kind'), ('catalog',), '変数型')
            choices = item.get('choices')
            if (not isinstance(choices, list) or not choices or len(choices) > len(CATALOG_PARAMETERS[path])
                    or any(not isinstance(x, str) or x not in CATALOG_PARAMETERS[path] for x in choices)
                    or len(set(choices)) != len(choices)):
                raise ValueError(path+': カタログ候補が不正です。')
            if 'lower' in item or 'upper' in item:
                raise ValueError(path+': カタログ候補には連続上下限を指定できません。')
            continue
        if 'choices' in item:
            raise ValueError(path+': 数値変数には上下限を指定してください。')
        kind, lower, upper = PARAMETERS[path]
        _choice(item.get('kind'), (kind,), '変数型')
        for bound in ('lower', 'upper'):
            item[bound] = _number(item.get(bound), path+'.'+bound, lower, upper, integer=kind == 'integer')
        if item['lower'] > item['upper']:
            raise ValueError(path+': 下限が上限より大きくなっています。')
    co = o['constraints']
    co['min_clearance_m'] = _number(co['min_clearance_m'], '最小隙間制約 [m]', .001, 1.)
    co['max_outer_diameter_m'] = _number(co['max_outer_diameter_m'], '最大外径 [m]', .0001, 2., nullable=True)
    co['band_response_drop_db'] = _number(co['band_response_drop_db'], '帯域内低下上限 [dB]', 0., 100., nullable=True)
    # All source/data still must be JSON-safe. Unknown future models are rejected,
    # not silently discarded, so a preview cannot certify different saved data.
    json.dumps(result, allow_nan=False)
    return result


def design_digest(design):
    normalized = normalize_design(design)
    return hashlib.sha256(json.dumps(normalized, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=False, allow_nan=False).encode('utf-8')).hexdigest()


def condition_name(design):
    d = normalize_design(design)
    c = d['coil']
    detail = (f"{d['pcb']['layers']}層_{d['pcb']['nominal_oz']}oz" if c['kind'] == 'pcb'
              else f"40um_{d['litz']['strands']}本")
    return f"RF_{c['kind'].upper()}_{detail}_{c['turns']}巻_内径{c['inner_diameter_m']*1e3:g}mm"
