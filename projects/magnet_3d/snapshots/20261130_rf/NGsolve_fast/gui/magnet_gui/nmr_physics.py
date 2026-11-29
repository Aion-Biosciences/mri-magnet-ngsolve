"""Data-only, ideal single-shot water proton NMR receive estimates.

No mesh generation, PDE solution, or case code import occurs in this module.
All signal voltages are open-circuit coil-referred RMS values. A common ideal
90-degree transmit phase is retained in a complex reciprocity integral; receive
sensitivity magnitudes are never summed as though their phases were equal.
"""
from __future__ import annotations

import copy
import math

import numpy as np
from scipy.special import ellipk, ellipe
from scipy.stats import qmc

from .geometry import geometry_bounds

FORMAT = 'magnet-nmr/1.0'
SETTINGS_FORMAT = 'magnet-nmr-settings/1.0'
MU0 = 4*math.pi*1e-7  # Preserve the static solver's permeability convention.
KB = 1.380649e-23
HBAR = 1.054571817e-34
NA = 6.02214076e23
GAMMA_HZ_T = 42.57638543e6  # Shielded proton in water, sphere, 25 C; CODATA 2022.
GAMMA_RAD_T_S = 2*math.pi*GAMMA_HZ_T
WATER_DENSITY_KG_M3 = 997.0474  # Nominal pure liquid water at 25 C, ambient pressure.
WATER_MOLAR_MASS_KG_MOL = 0.01801528
PROTON_DENSITY_M3 = 2*WATER_DENSITY_KG_M3/WATER_MOLAR_MASS_KG_MOL*NA
LEVELS = {'preview': (12, 14), 'standard': (14, 16, 18), 'fine': (16, 18, 20)}


def _number(value, label, minimum=None, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(label+' は有限の数値が必要です。')
    value = float(value)
    if minimum is not None and value < minimum or maximum is not None and value > maximum:
        raise ValueError(f'{label} は {minimum}〜{maximum} の範囲で指定してください。')
    return value


def _roi(project):
    roi = project.get('roi', {})
    if roi.get('shape') != 'ellipsoid':
        raise ValueError('励起体積には3次元の楕円体ROIが必要です。面積ROIから奥行を仮定しません。')
    try:
        center = np.asarray(roi['center_mm'], dtype=float)
        size = np.asarray(roi['full_dimensions_mm'], dtype=float)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('ROI中心・寸法が不正です。') from exc
    if center.shape != (3,) or size.shape != (3,) or not np.isfinite(center).all() or not np.isfinite(size).all() or np.any(size <= 0):
        raise ValueError('有限なROI中心と正の3次元寸法が必要です。')
    return center, size/2


def normalize_settings(project, settings=None):
    center, radii = _roi(project)
    if settings is None:
        settings = {}
    if not isinstance(settings, dict):
        raise ValueError('NMR設定はオブジェクトが必要です。')
    coil = settings.get('coil', {})
    if not isinstance(coil, dict):
        raise ValueError('コイル設定はオブジェクトが必要です。')
    default_diameter = float(2*max(radii[:2]))
    xy = coil.get('center_xy_mm', center[:2].tolist())
    if not isinstance(xy, (list, tuple)) or len(xy) != 2:
        raise ValueError('コイル中心XYは2個の数値で指定してください。')
    turns = _number(coil.get('turns', 3), '巻数', 1, 40)
    if turns != int(turns):
        raise ValueError('巻数は整数が必要です。')
    measured = coil.get('inductance_uH')
    q_values = settings.get('q_values', [10., 15., 20.])
    if not isinstance(q_values, (list, tuple)) or not 1 <= len(q_values) <= 8:
        raise ValueError('Qは1〜8個の値を指定してください。')
    result = dict(format=SETTINGS_FORMAT, nucleus='1H_water', sample='water_fills_ROI',
        half_bandwidth_hz=_number(settings.get('half_bandwidth_hz', 10000.), '励起半帯域 [Hz]', 1, 1e7),
        receive_bandwidth_hz=_number(settings.get('receive_bandwidth_hz', 20000.), '受信等価雑音帯域 [Hz]', 1, 1e8),
        temperature_K=_number(settings.get('temperature_K', 298.15), '試料温度 [K]', 250, 400),
        coil_temperature_K=_number(settings.get('coil_temperature_K', 298.15), 'コイル温度 [K]', 1, 500),
        nf_db=_number(settings.get('nf_db', 1.), 'NF [dB]', 0, 30),
        q_values=[_number(q, 'Q', 1, 1000) for q in q_values],
        accuracy=settings.get('accuracy', 'standard'),
        coil=dict(center_xy_mm=[_number(v, 'コイル中心 [mm]', -5000, 5000) for v in xy],
                  inner_diameter_mm=_number(coil.get('inner_diameter_mm', default_diameter), 'コイル内径 [mm]', .1, 1000),
                  turns=int(turns),
                  wire_diameter_mm=_number(coil.get('wire_diameter_mm', min(.5, default_diameter/10)), '線径 [mm]', .01, 20),
                  wire_gap_mm=_number(coil.get('wire_gap_mm', .5), '巻線間隙 [mm]', 0, 100),
                  clearance_mm=_number(coil.get('clearance_mm', 1.), '磁石からの最小隙間 [mm]', 1, 1000),
                  lift_mm=_number(coil.get('lift_mm', 0.), '追加高さ [mm]', 0, 1000),
                  inductance_uH=None if measured is None else _number(measured, '実測インダクタンス [µH]', .0001, 1e6)))
    if result['accuracy'] not in LEVELS:
        raise ValueError('計算精度は preview / standard / fine を指定してください。')
    if result['coil']['wire_diameter_mm']/(result['coil']['inner_diameter_mm']+result['coil']['wire_diameter_mm']) > .1:
        raise ValueError('細線近似のため、線材半径は最内周の中心線半径の10%以下にしてください。')
    return result


def circular_inductance_H(radii_m, wire_radius_m):
    """High-frequency thin round-wire external self + exact filament mutual L."""
    radii = np.asarray(radii_m, dtype=float)
    if radii.ndim != 1 or not radii.size or not np.isfinite(radii).all() or np.any(radii <= 0) or not math.isfinite(wire_radius_m) or wire_radius_m <= 0:
        raise ValueError('インダクタンスの形状が不正です。')
    if np.any(wire_radius_m/radii > .1) or np.any(np.diff(radii) < 2*wire_radius_m*(1-1e-12)):
        raise ValueError('細線モデルの範囲外、または巻線が重複しています。')
    value = float(np.sum(MU0*radii*(np.log(8*radii/wire_radius_m)-2)))
    for index, a in enumerate(radii):
        for b in radii[index+1:]:
            m = 4*a*b/(a+b)**2
            value += 2*MU0*math.sqrt(a*b)/math.sqrt(m)*((2-m)*ellipk(m)-2*ellipe(m))
    return value


def coil_geometry(project, settings=None):
    settings = normalize_settings(project, settings)
    coil = settings['coil']
    magnets = [body for body in project.get('bodies', []) if body.get('role') == 'magnet']
    if not magnets:
        raise ValueError('コイル基準面を定義する磁石がありません。')
    highest_magnet = max(geometry_bounds(body['geometry'])[1][2] for body in magnets)
    solids = [body for body in project.get('bodies', []) if body.get('role') in ('magnet', 'yoke')]
    highest_solid = max(geometry_bounds(body['geometry'])[1][2] for body in solids)
    # Conservative horizontal supporting plane: no arbitrary winding placement
    # can violate the global magnet/yoke clearance because all metal is below it.
    lower_face_z = highest_solid+coil['clearance_mm']+coil['lift_mm']
    center_z = lower_face_z+coil['wire_diameter_mm']/2
    radii = [coil['inner_diameter_mm']/2+coil['wire_diameter_mm']/2+
             index*(coil['wire_diameter_mm']+coil['wire_gap_mm']) for index in range(coil['turns'])]
    calculated = circular_inductance_H(np.asarray(radii)*.001, coil['wire_diameter_mm']*.0005)
    inductance = calculated if coil['inductance_uH'] is None else coil['inductance_uH']*1e-6
    return dict(kind='horizontal_concentric_circular_turns', center_mm=coil['center_xy_mm']+[center_z],
        normal=[0., 0., 1.], radii_mm=radii, wire_diameter_mm=coil['wire_diameter_mm'],
        inner_diameter_mm=coil['inner_diameter_mm'], outer_diameter_mm=2*radii[-1]+coil['wire_diameter_mm'],
        turns=coil['turns'], plane_z_mm=lower_face_z, centerline_z_mm=center_z,
        base_plane_z_mm=highest_solid+coil['clearance_mm'], highest_magnet_z_mm=highest_magnet,
        highest_solid_z_mm=highest_solid, minimum_magnet_clearance_mm=lower_face_z-highest_magnet,
        minimum_solid_clearance_mm=lower_face_z-highest_solid,
        clearance_definition='全磁石・ヨーク上端から導体下面までの保守的な鉛直距離。中心線ではありません。',
        inductance_H=inductance, calculated_inductance_H=calculated,
        inductance_source='thin_wire_estimate' if coil['inductance_uH'] is None else 'user_measured',
        model='同方向電流の同心円巻線。引出線と巻線間の短い接続線、RF金属応答はモデル外。')


def coil_field_T_per_A(points_mm, geometry):
    """Analytic Biot-Savart field for circular filaments, with axial limit."""
    points = np.asarray(points_mm, dtype=float)
    if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all():
        raise ValueError('コイル磁場の座標は有限なN×3配列が必要です。')
    relative = (points-np.asarray(geometry['center_mm']))*.001
    x, y, z = relative.T
    rho = np.hypot(x, y)
    result = np.zeros_like(relative)
    wire_radius = geometry['wire_diameter_mm']*.0005
    for a in np.asarray(geometry['radii_mm'])*.001:
        d2 = (a-rho)**2+z*z
        if np.any(d2 <= (1.05*wire_radius)**2):
            raise ValueError('ROI試料がコイル導体またはその細線近似近傍に入ります。コイル位置・寸法を変更してください。')
        on_axis = rho <= a*1e-6
        # The axial series removes cancellation of elliptic-integral terms.
        result[on_axis, 2] += MU0*a*a/(2*(a*a+z[on_axis]**2)**1.5)
        radial = ~on_axis
        r, zz = rho[radial], z[radial]
        denominator = (a+r)**2+zz*zz
        m = np.minimum(4*a*r/denominator, np.nextafter(1., 0.))
        K, E = ellipk(m), ellipe(m)
        prefactor = MU0/(2*math.pi*np.sqrt(denominator))
        br = prefactor*zz/r*(-K+(a*a+r*r+zz*zz)/d2[radial]*E)
        bz = prefactor*(K+(a*a-r*r-zz*zz)/d2[radial]*E)
        result[radial, 0] += br*x[radial]/r
        result[radial, 1] += br*y[radial]/r
        result[radial, 2] += bz
    if not np.isfinite(result).all():
        raise ValueError('コイル磁場の計算が有限値になりません。')
    return result


def equilibrium_magnetization_A_m(magnitude_T, temperature_K=298.15):
    return PROTON_DENSITY_M3*GAMMA_RAD_T_S**2*HBAR**2*np.asarray(magnitude_T)/(4*KB*temperature_K)


def _transmit_axis(center_B):
    direction = center_B/np.linalg.norm(center_B)
    axis = np.array([0., 0., 1.])
    axis -= np.dot(axis, direction)*direction
    if np.linalg.norm(axis) < .1:
        axis = np.eye(3)[np.argmin(np.abs(direction))]
        axis -= np.dot(axis, direction)*direction
    return axis/np.linalg.norm(axis)


def signal_density_complex_V_m3(B_T, coil_b_T_A, transmit_axis, temperature_K=298.15):
    """Peak EMF phasor density at t=0, before a common arbitrary phase rotation.

    e1 is the post-90-degree magnetization axis. e2 is its local precession
    quadrature. Summation precedes magnitude/RMS conversion.
    """
    field, sensitivity = np.asarray(B_T), np.asarray(coil_b_T_A)
    magnitude = np.linalg.norm(field, axis=1)
    if np.any(magnitude <= 1e-12):
        raise ValueError('ゼロ磁場近傍では共通のNMR励起・位相を定義できません。')
    normal = field/magnitude[:, None]
    tx = np.broadcast_to(transmit_axis, normal.shape).copy()
    tx -= np.sum(tx*normal, axis=1)[:, None]*normal
    norm_tx = np.linalg.norm(tx, axis=1)
    if np.any(norm_tx < 1e-6):
        raise ValueError('ROI内で理想励起軸が静磁場と平行です。単一位相90°モデルの適用外です。')
    tx /= norm_tx[:, None]
    e1 = np.cross(tx, normal)
    e2 = np.cross(normal, e1)
    coupling = np.sum(sensitivity*e1, axis=1)+1j*np.sum(sensitivity*e2, axis=1)
    return GAMMA_RAD_T_S*magnitude*equilibrium_magnetization_A_m(magnitude, temperature_K)*coupling


def _field(evaluator, points):
    field = np.asarray(evaluator(points), dtype=float)
    if field.shape != points.shape or not np.isfinite(field).all():
        raise ValueError('保存3D場から有限なXYZ磁束密度を取得できません。')
    return field


def _points(project, power):
    center, radii = _roi(project)
    uniform = qmc.Sobol(d=3, scramble=False).random_base2(power)
    radius = np.cbrt(uniform[:, 0])
    cosine = 2*uniform[:, 1]-1
    sine = np.sqrt(np.maximum(0., 1-cosine*cosine))
    angle = 2*math.pi*uniform[:, 2]
    unit = radius[:, None]*np.column_stack([sine*np.cos(angle), sine*np.sin(angle), cosine])
    return center+unit*radii


def evaluate_nmr(project, evaluate_air, settings=None):
    settings = normalize_settings(project, settings)
    center, radii = _roi(project)
    geometry = coil_geometry(project, settings)
    center_B = _field(evaluate_air, center[None, :])[0]
    center_magnitude = float(np.linalg.norm(center_B))
    if center_magnitude <= 1e-12:
        raise ValueError('ROI中心の静磁場がゼロです。NMR評価できません。')
    fc = GAMMA_HZ_T*center_magnitude
    if settings['half_bandwidth_hz'] >= fc:
        raise ValueError('励起半帯域は中心共鳴周波数より小さく指定してください。')
    transmit_axis = _transmit_axis(center_B)
    volume = float(4*math.pi/3*np.prod(radii))
    levels, phasors, masks = [], [], []
    previous_count = 0
    convergence = False
    pct_tolerance = .05 if settings['accuracy'] == 'fine' else .15
    signal_tolerance = .003 if settings['accuracy'] == 'fine' else .01
    selected_preview = outside_preview = None
    last_points = None
    for power in LEVELS[settings['accuracy']]:
        points = _points(project, power)
        fresh = points[previous_count:]
        B = _field(evaluate_air, fresh)
        magnitude = np.linalg.norm(B, axis=1)
        active = np.abs(GAMMA_HZ_T*magnitude-fc) <= settings['half_bandwidth_hz']
        # Check the whole sampled ROI for conductor intersections, even where
        # spins are outside the selected frequency band.
        sensitivity = coil_field_T_per_A(fresh, geometry)
        density = np.zeros(len(fresh), dtype=complex)
        if np.any(active):
            density[active] = signal_density_complex_V_m3(B[active], sensitivity[active], transmit_axis, settings['temperature_K'])
        phasors.append(density)
        masks.append(active)
        all_active = np.concatenate(masks)
        total_count = len(points)
        integral = np.sum(np.concatenate(phasors), dtype=np.complex128)*volume*1e-9/total_count
        selected_volume = volume*float(np.count_nonzero(all_active))/total_count
        signal = float(abs(integral)/math.sqrt(2))
        level = dict(points=total_count, power=power, volume_mm3=selected_volume,
                     percent=100*selected_volume/volume, signal_rms_V=signal,
                     signal_phasor_peak_V=[float(integral.real), float(integral.imag)])
        if levels:
            level['volume_change_percentage_points'] = abs(level['percent']-levels[-1]['percent'])
            level['signal_relative_change'] = abs(signal-levels[-1]['signal_rms_V'])/max(signal, levels[-1]['signal_rms_V'], 1e-30)
            convergence = (level['volume_change_percentage_points'] <= pct_tolerance and
                           level['signal_relative_change'] <= signal_tolerance)
        levels.append(level)
        previous_count = total_count
        last_points = points
        if convergence:
            break
    all_active = np.concatenate(masks)
    selected_indices, outside_indices = np.flatnonzero(all_active), np.flatnonzero(~all_active)
    def preview(indices, maximum):
        if len(indices) > maximum:
            indices = indices[np.linspace(0, len(indices)-1, maximum, dtype=int)]
        return last_points[indices].tolist()
    selected_preview, outside_preview = preview(selected_indices, 1800), preview(outside_indices, 600)
    effective_temperature = 290*(10**(settings['nf_db']/10)-1)
    q_results = []
    for quality in settings['q_values']:
        resistance = 2*math.pi*fc*geometry['inductance_H']/quality
        noise = math.sqrt(4*KB*resistance*(settings['coil_temperature_K']+effective_temperature)*settings['receive_bandwidth_hz'])
        q_results.append(dict(q=quality, resistance_ohm=resistance, signal_rms_V=levels[-1]['signal_rms_V'],
                             noise_rms_V=noise, snr=levels[-1]['signal_rms_V']/noise,
                             resonator_intrinsic_bandwidth_hz=fc/quality,
                             snr_db=None if signal == 0 else 20*math.log10(signal/noise)))
    warnings = [
        '理想90°励起直後・熱平衡・単発受信の概算です。FID減衰、受信デッドタイム、飽和、積算は含みません。',
        '空間中の細線コイル感度を使用。経験Qは損失の仮定であり、磁石・ヨークによるRF感度やLの変化を再現しません。',
        '無損失整合と帯域内の平坦な伝達を仮定。共振器Qと受信等価雑音帯域は別です。',
        '体積の細分化差は数値収束の目安であり、FEM場や体積の厳密な誤差保証ではありません。']
    if not convergence:
        warnings.append('指定精度の最大点数で細分化差の目標に達していません。高精度で再評価してください。')
    if settings['temperature_K'] != 298.15:
        warnings.append('水のプロトン密度は25℃の公称値に固定し、指定温度は熱平衡磁化へ適用しています。')
    if any(max(2*settings['half_bandwidth_hz'], settings['receive_bandwidth_hz']) > .3*fc/quality for quality in settings['q_values']):
        warnings.append('励起全帯域または受信雑音帯域が一部Qの共振器帯域の30%を超えています。平坦伝達の仮定を確認し、実回路の周波数応答を考慮してください。')
    return dict(format=FORMAT, status='estimated' if convergence else 'refinement_limit', settings=copy.deepcopy(settings),
        center_mm=center.tolist(), center_B_T=center_B.tolist(), center_magnitude_T=center_magnitude,
        center_frequency_hz=fc, frequency_bounds_hz=[fc-settings['half_bandwidth_hz'], fc+settings['half_bandwidth_hz']],
        field_half_width_T=settings['half_bandwidth_hz']/GAMMA_HZ_T,
        excitation=dict(volume_mm3=levels[-1]['volume_mm3'], roi_volume_mm3=volume, percent=levels[-1]['percent'],
            convergence=dict(converged=convergence, levels=levels,
                volume_tolerance_percentage_points=pct_tolerance, signal_relative_tolerance=signal_tolerance,
                volume_change_percentage_points=levels[-1].get('volume_change_percentage_points'),
                signal_relative_change=levels[-1].get('signal_relative_change'),
                method='Nested deterministic unscrambled Sobol points mapped uniformly into ellipsoid; equal weights sum to exact ROI volume.',
                seed=None, scramble=False, error_certified=False)),
        coil=geometry, q_results=q_results, effective_amplifier_noise_temperature_K=effective_temperature,
        transmit_phase_axis=transmit_axis.tolist(), preview_points_mm=selected_preview,
        preview_outside_points_mm=outside_preview, sampling_points=previous_count,
        constants=dict(mu0_H_m=MU0, kB_J_K=KB, hbar_J_s=HBAR, gamma_Hz_T=GAMMA_HZ_T,
                       proton_density_m3=PROTON_DENSITY_M3, water_density_kg_m3=WATER_DENSITY_KG_M3,
                       water_molar_mass_kg_mol=WATER_MOLAR_MASS_KG_MOL),
        definitions=dict(volume='ROI内で |gamma/(2pi)*|B(r)| - f(ROI中心)| <= 励起半帯域 を満たす全体積。ROI外は常に除外。',
            frequency='25℃の水中遮蔽プロトンの磁気回転比。ROI平均ではなく中心点の |B| が基準。',
            signal='開放端コイル換算の信号RMS。位相付き相反積分のピーク振幅をsqrt(2)で割る。',
            phase='ROI中心B0に垂直な固定実験室励起軸を各点の横方向へ射影した理想90°。t=0の複素電圧を積分後に絶対値化。',
            noise='sqrt(4*kB*R_eff*(Tcoil+290*(10^(NF/10)-1))*ENBW)。コイル開放端へ換算。',
            snr='信号RMS / 雑音RMS。NFは共鳴周波数・理想整合条件で成立すると仮定。',
            q='コイル・試料・近接金属・同調部品の受動損失を含む共振器Q。受信器への外部結合を除く。R_eff=2pi*f_center*L/Q。',
            receive_bandwidth='励起幅と独立した受信等価雑音帯域。信号だけにQを乗算しない。',
            inductance='丸線の高周波外部自己L + 同軸円形フィラメント相互L。内部L、引出線、近接金属は未考慮。実測入力で上書き可能。',
            sample_clearance='ROI標本点が導体中心線から線材半径の1.05倍以内なら評価を拒否。連続な試料／導体の干渉判定ではありません。',
            sample='ROI全体に公称純水のプロトン密度を仮定。25℃・通常熱平衡・完全回復。'),
        references=['https://physics.nist.gov/cuu/pdf/RevModPhys.97.025002.pdf',
                    'https://www.sciencedirect.com/science/article/pii/S1090780711003302',
                    'https://www.keysight.com/us/en/assets/7018-06829/application-notes/5952-3706.pdf',
                    'https://dlmf.nist.gov/19.34'], warnings=warnings, new_FEM_solves=0)
