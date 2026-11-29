"""Cheap, data-only prerequisites for the current CPU RF device pipeline.

This is not a physical or numerical acceptance certificate. It performs no
mesh construction, file access, NGSolve import, DC sampling or field solve.
Saved-field bias support, geometry/IBC validity and convergence remain checks
of the actual pipeline. Missing material values are never replaced by zero.
"""
from __future__ import annotations

import math

from .rf_schema import normalize_design
from .rf_material_law import evaluate_material

FORMAT = 'magnet-rf-preflight/1.0'
MAGNETIC = ('conductivity_S_m', 'mu_r_real', 'mu_r_loss')
DIELECTRIC = ('conductivity_S_m', 'epsilon_r', 'loss_tangent')


def require_nonmagnetic_volume(material_id, evaluated):
    """Reject unsupported magnetic volume properties instead of ignoring them."""
    if (not math.isclose(evaluated['mu_r_real'], 1., rel_tol=0., abs_tol=1e-12) or
            not math.isclose(evaluated['mu_r_loss'], 0., rel_tol=0., abs_tol=1e-12)):
        raise ValueError(material_id+' volume RF model requires explicitly nonmagnetic mu_r_real=1 and mu_r_loss=0; magnetic volume materials are not implemented')


def preflight_device(project, design, *, frequency_hz=None):
    """Return ``{ready, issues, warnings}`` for normalized SI prerequisites.

    Issues/warnings are records with stable ``code``, ``path`` and ``message``.
    ``frequency_hz`` is the actual ROI-center resonance if already known; leave
    it None rather than inventing a nominal frequency. A ready result still
    defers body material applicability to the saved-DC local bias samples.
    """
    issues, warnings = [], []

    def add(destination, code, path, message):
        row = dict(code=code, path=path, message=message)
        if row not in destination:
            destination.append(row)

    def issue(code, path, message):
        add(issues, code, path, message)

    def warn(code, path, message):
        add(warnings, code, path, message)

    def result(checked=()):
        return dict(format=FORMAT, ready=not issues, issues=issues, warnings=warnings,
                    checked_materials=sorted(set(checked)), scope='input_prerequisites_only',
                    deferred_checks=['saved_DC_local_bias_material_applicability',
                                     'exact_geometry_contacts_and_ROI_clearance',
                                     'skin_depth_and_surface_impedance_applicability',
                                     'EQS_perturbation_bound_and_mesh_domain_convergence',
                                     'linear_residual_power_balance_and_ROI_quadrature'])

    try:
        design = normalize_design(design)
    except (ValueError, TypeError, KeyError) as exc:
        issue('invalid_design', 'design', str(exc))
        return result()
    if not isinstance(project, dict) or not isinstance(project.get('bodies', []), list):
        issue('invalid_project', 'project.bodies', '磁石・ヨークの部品配列が必要です。')
        return result()
    bodies = [body for body in project.get('bodies', []) if isinstance(body, dict) and body.get('role') in ('magnet', 'yoke')]
    numerics, circuit, receiver = design['numerics'], design['circuit'], design['receiver']
    expected_backend = 'gpu' if numerics['linear_backend']=='cudss' else 'cpu'
    if numerics['backend'] != expected_backend:
        issue('backend_mismatch', 'numerics.backend', 'cuDSSはGPU、UMFPACK/PARDISOはCPUを指定してください。')
    if numerics['order'] not in (1, 2, 3):
        issue('unsupported_order', 'numerics.order', '複素RFの要素次数は1～3を指定してください。')
    if numerics['relative_tolerance'] > 1e-8:
        issue('residual_tolerance', 'numerics.relative_tolerance', '複素RFの真の相対残差基準は1e-8以下が必要です。')
    if circuit['matching'] != 'ideal':
        issue('unsupported_matching', 'circuit.matching', '指定した任意整合回路の解析は未対応です。理想整合を選んでください。')
    if receiver['observation'] == 'receiver_output':
        warn('receiver_output_unavailable', 'receiver.observation', '回路出力SNRは未実装です。明示した理想源端SNRと回路帯域のみを評価します。')
    for key in ('capacitor_esr_ohm', 'capacitor_esl_H'):
        if circuit[key] is None:
            warn('ideal_capacitor_assumption', 'circuit.'+key, key+'が未設定のため、回路評価では理想0の仮定を記録します。')
    if circuit['external_coupling_beta'] is None and circuit['external_coupling'] != 'critical':
        warn('loaded_q_undetermined', 'circuit.external_coupling', '外部結合βが数値未定のためQloadedは未評価になります。')

    f0 = frequency_hz if frequency_hz is not None else numerics['frequency_hz']
    if f0 is not None:
        if isinstance(f0, bool) or not isinstance(f0, (int, float)) or not math.isfinite(f0) or f0 <= 0:
            issue('invalid_frequency', 'frequency_hz', '実際の中心共鳴周波数には正の有限値が必要です。')
            f0 = None
        elif (frequency_hz is not None and numerics['frequency_hz'] is not None and
              not math.isclose(f0, numerics['frequency_hz'], rel_tol=1e-6, abs_tol=.01)):
            issue('center_frequency_mismatch', 'numerics.frequency_hz', '指定周波数が保存B0のROI中心共鳴周波数と一致しません。空欄なら自動設定します。')
    frequencies = sorted(set(numerics['frequencies_hz']+design['storage']['full_field_frequencies_hz']))
    if f0 is not None:
        frequencies = sorted(set((numerics['frequencies_hz'] or [.75*f0, f0, 1.25*f0])+
                                 design['storage']['full_field_frequencies_hz']+[float(f0)]))
        if len(frequencies) > 17 or not frequencies[0] < f0 < frequencies[-1]:
            issue('unsupported_sweep', 'numerics.frequencies_hz', 'ROI中心の両側を含み、中心込みで3～17点の周波数を指定してください。')
    elif frequencies and (numerics['frequencies_hz'] and len(frequencies) < 2 or len(frequencies) > 17):
        issue('unsupported_sweep', 'numerics.frequencies_hz', 'RF掃引は中心込みで3～17点が必要です。中心未確定時も2点未満・17点超は使えません。')
    if f0 is None:
        warn('frequency_pending', 'numerics.frequency_hz', '中心周波数と周波数依存物性の適用範囲は保存B0を読み込んだ後に検査します。')

    coatings = design['coatings']
    if bodies:
        if coatings['contact'] != 'conductive':
            issue('unsupported_contact', 'coatings.contact', '現在の金属表面モデルは理想導通接触のみ対応します。未確認・絶縁接触では求解できません。')
        if coatings['contact_resistance_ohm'] != 0:
            issue('contact_resistance_required', 'coatings.contact_resistance_ohm', '理想導通接触の仮定として接触抵抗0 Ωを明示してください。未設定・有限抵抗は対応していません。')
    contexts = [('Cu', MAGNETIC, 'winding', 0., receiver['coil_temperature_K'], True),
                ('water', tuple(dict.fromkeys(MAGNETIC+DIELECTRIC)), 'water', 0., receiver['temperature_K'], False)]
    if design['coil']['kind'] == 'pcb':
        contexts.append(('FR4', tuple(dict.fromkeys(MAGNETIC+DIELECTRIC)), 'substrate', 0., design['materials']['FR4']['temperature_K'], False))
    else:
        wire = design['litz']
        if wire['termination'] != 'all_strands':
            issue('litz_termination', 'litz.termination', '現在のリッツモデルは全素線が端末接続される条件のみ対応します。')
        limit = math.pi/(2*math.sqrt(3))
        if wire['strands']*(wire['insulated_diameter_m']/wire['bundle_diameter_m'])**2 >= limit:
            issue('litz_bundle_packing', 'litz.bundle_diameter_m', '被覆素線が現在の丸線束モデルの最密充填限界に収まりません。')
        if wire['twist_pitch_m'] is None or wire['twist_structure'] in ('', 'unknown'):
            warn('litz_twist_unverified', 'litz.twist_pitch_m', '撚り構造は未確認です。等電流の局所均質化モデルとして計算し、実製品精度・最適化適格性は認定しません。')

    roles = {body['role'] for body in bodies}
    for role, substrate, stack_name in (('magnet', 'NdFeB', 'magnet_layers'), ('yoke', 'SS400', 'yoke_layers')):
        if role not in roles:
            continue
        contexts.append((substrate, MAGNETIC, role, None, design['materials'][substrate]['temperature_K'], True))
        for index, layer in enumerate(coatings[stack_name]):
            path = f'coatings.{stack_name}.{index}'
            if layer['thickness_m'] is None:
                issue('unknown_plating_thickness', path+'.thickness_m', '既存めっき厚を数値で指定してください。未知厚を0には置き換えません。')
            elif layer['status'] == 'unknown':
                warn('plating_provenance_unverified', path+'.status', 'めっき厚は入力されていますが、その出典・仮定の状態が未確認です。')
            # The device solver queries every declared layer before omitting a
            # zero-thickness one in the diffusion model; check the same data.
            material = layer['material_id']
            contexts.append((material, MAGNETIC, role+'_plating', None,
                             design['materials'][material]['temperature_K'], layer['thickness_m'] != 0))
    extra = coatings['additional_cu']
    extra_applies = (extra['thickness_m'] > 0 and
                     (extra['target'] == 'both' and bodies or extra['target'] == 'magnets' and 'magnet' in roles or
                      extra['target'] == 'yoke' and 'yoke' in roles))
    if extra_applies:
        # Top-only copper is assigned by the device's facewise geometry model.
        # Curved surfaces, contact masks and thin regions need that exact
        # geometry check; coverage alone is no longer an unsupported input.
        contexts.append(('Cu', MAGNETIC, 'additional_copper', None, design['materials']['Cu']['temperature_K'], True))

    checked, checked_contexts = [], set()
    for material_id, required, context, bias, temperature, conductive in contexts:
        material = design['materials'][material_id]
        path = 'materials.'+material_id
        checked.append(material_id)
        signature = (material_id, required, bias, temperature, conductive)
        if signature in checked_contexts:
            continue
        checked_contexts.add(signature)
        if material['status'] == 'unknown':
            issue('unknown_material', path+'.status', material_id+' のRF物性の情報状態が未設定です。')
        elif material['status'] == 'assumed':
            if not numerics['allow_assumed_materials']:
                issue('assumptions_not_enabled', 'numerics.allow_assumed_materials', '仮定物性 '+material_id+' を使うには仮定物性の使用を明示してください。')
            else:
                warn('assumed_material', path+'.status', material_id+' は実測同定済みではなく、出典付き仮定値として扱います。')
        if not material['source'].strip():
            issue('material_source_required', path+'.source', material_id+' の出典または仮定の説明が必要です。')
        values = {}
        for key in required:
            available = [row[key] for row in material['samples'] if row.get(key) is not None]
            if not available and material.get(key) is not None:
                available = [material[key]]
            values[key] = available
            if not available:
                issue('unknown_material_property', path+'.'+key, material_id+' の '+key+' は必須です。数値または物性標本を指定してください。')
            if available and not any(row.get(key) is not None for row in material['samples']) and not numerics['allow_assumed_materials']:
                for axis in ('frequency_hz', 'bias_A_m', 'temperature_K'):
                    if material.get(axis) is None:
                        issue('unknown_material_applicability', path+'.'+axis, material_id+' の定数物性の '+axis+' 適用範囲が未設定です。')
        sigma = values.get('conductivity_S_m', [])
        magnetic = values.get('mu_r_loss', [])
        dielectric = values.get('loss_tangent', [])
        if conductive and sigma and all(v <= 0 for v in sigma):
            issue('conductivity_required', path+'.conductivity_S_m', material_id+' は導体・表面拡散モデルのため正の導電率が必要です。')
        if any(v > 0 for v in magnetic):
            definition = material['magnetic_loss_model']
            if definition == 'unspecified' or any(v > 0 for v in sigma) and definition != 'intrinsic':
                issue('magnetic_loss_definition', path+'.magnetic_loss_model', material_id+' の導電率と磁気損失を二重計上しない固有損失の定義が必要です。')
        if any(v > 0 for v in dielectric):
            definition = material['dielectric_loss_model']
            if definition == 'unspecified' or any(v > 0 for v in sigma) and definition != 'polarization_only':
                issue('dielectric_loss_definition', path+'.dielectric_loss_model', material_id+' の誘電損失の定義を指定し、導電損失との二重計上を避けてください。')
        volume_context = context in ('winding', 'water', 'substrate')
        if volume_context and f0 is None:
            real_mu, loss_mu = values.get('mu_r_real', []), values.get('mu_r_loss', [])
            if (any(not math.isclose(v, 1., rel_tol=0., abs_tol=1e-12) for v in real_mu) or
                    any(not math.isclose(v, 0., rel_tol=0., abs_tol=1e-12) for v in loss_mu)):
                issue('unsupported_volume_permeability', path, material_id+' の体積モデルは μr=1・磁気損失0のみ対応します。入力値を無視して求解はしません。')
        if f0 is not None:
            if all(values.values()):
                possible_biases = [bias] if bias is not None else sorted(set(
                    [0.]+([material['bias_A_m']] if material['bias_A_m'] is not None else [])+
                    [row['bias_A_m'] for row in material['samples']]))
                for frequency in frequencies:
                    failure = None
                    for candidate_bias in possible_biases:
                        try:
                            evaluated = evaluate_material(material, frequency, bias_A_m=candidate_bias, temperature_K=temperature,
                                required=required, magnetic_loss_model=material['magnetic_loss_model'],
                                dielectric_loss_model=material['dielectric_loss_model'],
                                allow_assumed=numerics['allow_assumed_materials'])
                            if volume_context:
                                try:
                                    require_nonmagnetic_volume(material_id, evaluated)
                                except ValueError as exc:
                                    issue('unsupported_volume_permeability', path, str(exc))
                            for note in evaluated['warnings']:
                                warn('material_applicability_assumption', path, material_id+': '+note)
                            failure = None
                            break
                        except ValueError as exc:
                            failure = str(exc)
                    if failure:
                        issue('material_operating_point', path, f'{material_id} ({context}, {frequency:g} Hz): '+failure)
        if bias is None:
            warn('body_bias_pending', path, material_id+' の適用範囲は保存B0から得る金属部品位置のDCバイアスで改めて検査します。')
    return result(checked)
