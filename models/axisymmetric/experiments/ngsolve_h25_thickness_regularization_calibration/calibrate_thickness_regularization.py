"""Read-only H25 value-scale calibration. No NGSolve import, FEM, or optimization.

All lengths are mm unless a suffix explicitly says otherwise. Thickness is the
actual 49-node, 48-line physical front minus the actual fixed back, not spline
coefficients. Dependencies: Python 3.11+, NumPy, SciPy. Use --capture-source once
to make an independent, hash-verified snapshot; subsequent runs use that snapshot.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
import platform
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import scipy
from scipy.interpolate import BSpline

ROOT = Path(__file__).resolve().parent
FINE = 'results/D100_H25_T8_04_sensors2024_candidate'
SOURCES = [
    'deliverables/profile_D100_H25_T8.csv',
    'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json',
    'study/conditions.json', 'study/summary.json', 'study/selected_candidate.json',
    'study/final_stationarity.json', 'study/opt_box45_flat8/result.json',
    'inputs/D100_H25_T8_candidate/profile.csv',
    'inputs/D100_H25_T8_candidate/reference.json',
    FINE + '/result.json', FINE + '/field_192.npz',
    'shape_adjoint.py', 'axisym.py', 'optimize_small.py',
]


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False,
                                    allow_nan=False) + '\n', encoding='utf-8')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def inventory(root):
    return {str(p.relative_to(root)).replace('\\', '/'): sha(p)
            for p in sorted(root.rglob('*')) if p.is_file()}


def write_csv(path, rows):
    with Path(path).open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def exact_statistics(r, t):
    """Uniform dr/R integral of a piecewise-linear physical thickness."""
    r, t = np.asarray(r, float), np.asarray(t, float)
    if r.shape != t.shape or r.ndim != 1 or len(r) < 2:
        raise ValueError('Expected equal-length 1-D radius and thickness arrays')
    h = np.diff(r)
    if not np.isfinite(r).all() or not np.isfinite(t).all() or np.any(h <= 0):
        raise ValueError('Nonfinite data or non-increasing radius')
    if r[0] != 0:
        raise ValueError('The requested integral starts at r=0')
    R = r[-1]
    mean = float(np.sum(h * (t[:-1] + t[1:]) / 2) / R)
    d = t - mean
    var = float(np.sum(h * (d[:-1]**2 + d[:-1]*d[1:] + d[1:]**2)/3)/R)
    second = float(np.sum(h*(t[:-1]**2+t[:-1]*t[1:]+t[1:]**2)/3)/R)
    return dict(mean_mm=mean, variance_mm2=var, standard_deviation_mm=math.sqrt(var),
                second_moment_mm2=second, min_mm=float(t.min()), max_mm=float(t.max()))


def gauss_statistics(r, t):
    """Independent two-point Gauss integral, exact for each quadratic integrand."""
    x = np.array([-1, 1])/math.sqrt(3)
    alpha = (1+x)/2
    v = t[:-1, None]*(1-alpha)+t[1:, None]*alpha
    h = np.diff(r)
    mean = float(np.sum(h[:, None]*v/2)/r[-1])
    var = float(np.sum(h[:, None]*(v-mean)**2/2)/r[-1])
    return mean, var


def mass_matrices(r):
    """q gives exact mean; Q is the P1 consistent mass matrix divided by R."""
    n, R = len(r), r[-1]
    Q, q = np.zeros((n, n)), np.zeros(n)
    for i, h in enumerate(np.diff(r)):
        Q[i:i+2, i:i+2] += h/(6*R)*np.array([[2., 1.], [1., 2.]])
        q[i:i+2] += h/(2*R)
    return q, Q


def face_matrix(config):
    # Exact mapping in the archived shape_adjoint.face_map, not a spline integral.
    raw = np.zeros((12, 10))
    raw[0, 0] = raw[1, 0] = 1
    for i in range(1, 10):
        raw[i+1, i] = 1
    return BSpline(config['knot_vector_u'], raw, 3)(config['render_u'])


def projected_gradient(gradient, p, low, high):
    g = np.array(gradient, copy=True)
    g[(np.isclose(p, low, atol=1e-10, rtol=0)) & (g > 0)] = 0
    g[(np.isclose(p, high, atol=1e-10, rtol=0)) & (g < 0)] = 0
    return g


def self_checks():
    r = np.array([0., .4, 2.3, 5.])
    linear = 2+3*r
    s = exact_statistics(r, linear)
    assert abs(s['mean_mm']-9.5) < 1e-13
    assert abs(s['variance_mm2']-18.75) < 1e-12
    assert exact_statistics(r, np.full(4, 8.))['variance_mm2'] == 0
    u = np.array([4., 9., 1., 3.])
    a = exact_statistics(r, u)
    b = exact_statistics(r, u+11.25)
    assert abs(a['variance_mm2']-b['variance_mm2']) < 1e-12
    refined_r = np.sort(np.r_[r, (r[:-1]+r[1:])/2])
    refined = exact_statistics(refined_r, np.interp(refined_r, r, u))
    assert abs(refined['variance_mm2']-a['variance_mm2']) < 1e-12
    assert abs(refined['mean_mm']-a['mean_mm']) < 1e-12
    si = exact_statistics(r*.001, u*.001)
    assert abs(si['variance_mm2']*1e6-a['variance_mm2']) < 1e-11
    # SI function outputs have the input's length unit despite the default keys.
    return ['analytic linear function on nonuniform intervals', 'constant thickness',
            'uniform-thickness-shift invariance', 'line subdivision invariance',
            'mm-to-m unit covariance']


def calibrate(source, output):
    start = time.perf_counter()
    source_hashes = {f: sha(source/f) for f in SOURCES}
    conditions = read_json(source/'study/conditions.json')
    summary = read_json(source/'study/summary.json')
    opt = read_json(source/'study/opt_box45_flat8/result.json')
    station = read_json(source/'study/final_stationarity.json')
    selected = read_json(source/'study/selected_candidate.json')
    fine = read_json(source/FINE/'result.json')
    config = read_json(source/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json')['parameterization']
    profile = np.genfromtxt(source/'deliverables/profile_D100_H25_T8.csv', delimiter=',', names=True)
    physical = np.genfromtxt(source/'inputs/D100_H25_T8_candidate/profile.csv', delimiter=',', names=True)
    reference = read_json(source/'inputs/D100_H25_T8_candidate/reference.json')
    r, front = profile['r_mm'], profile['front_z_mm']
    back = np.full_like(front, conditions['pole_back_z_mm'])
    t = front-back
    assert len(r) == 49 and len(np.diff(r)) == 48
    assert conditions['diameter_mm'] == 100 and conditions['H_mm'] == 25
    assert conditions['initial_pole_thickness_mm'] == 8 and np.all(back == -8)
    assert reference['radius_mm'] == 50 and reference['initial_pole_thickness_mm'] == 8
    assert np.allclose(np.diff(r), 50/48, rtol=0, atol=1e-13)
    assert np.array_equal(r, physical['r_mm']) and np.array_equal(front, physical['front_z_mm'])
    assert np.max(abs(t-profile['thickness_mm'])) < 1e-13
    p = np.asarray(selected['p_mm'])
    assert np.array_equal(p, np.asarray(opt['p_mm'])) and np.array_equal(p, np.asarray(station['p_mm']))
    M = face_matrix(config)
    assert np.max(abs(M@p-front)) < 1e-13
    assert np.max(abs(r-50*np.asarray(config['render_u']))) < 1e-13
    # Old SHAPE_GRADIENT_NEXT_STAGE prose describes D80/T5; its knots and u only
    # are used. Actual D100/T8 conditions and physical profile are authoritative.
    stats = exact_statistics(r, t)
    mean, var = stats['mean_mm'], stats['variance_mm2']
    gauss_mean, gauss_var = gauss_statistics(r, t)
    q, Q = mass_matrices(r)
    V = Q-np.outer(q, q)
    Jt = var/(1.0**2)  # denominator is (1 mm)^2
    nodal_gradient = 2*Q@(t-mean)/(1.0**2)
    gt = M.T@nodal_gradient  # derivative w.r.t. p measured in mm, units 1/mm
    hessian = 2*M.T@V@M
    fd_errors = []
    for eps in [1e-3, 1e-4, 1e-5]:
        fd = np.array([(exact_statistics(r, t+eps*M[:, j])['variance_mm2']-
                        exact_statistics(r, t-eps*M[:, j])['variance_mm2'])/(2*eps)
                       for j in range(10)])
        fd_errors.append(dict(step_mm=eps, max_absolute_error_per_mm=float(abs(fd-gt).max())))
    assert max(x['max_absolute_error_per_mm'] for x in fd_errors) < 5e-8
    assert abs(gauss_mean-mean) < 1e-13 and abs(gauss_var-var) < 1e-12
    assert abs(q@t-mean) < 1e-13 and abs(t@V@t-var) < 1e-12
    assert abs(nodal_gradient.sum()) < 1e-13
    assert np.linalg.eigvalsh(hessian).min() > -1e-12
    si = exact_statistics(r*.001, t*.001)
    assert abs(si['variance_mm2']*1e6-var) < 1e-11
    uniform_mean = float(t.mean())
    uniform_var = float(np.mean((t-uniform_mean)**2))
    trap_var = float(q@((t-mean)**2))
    trap_excess = float(np.sum(np.diff(r)*np.diff(t)**2)/(6*r[-1]))
    assert abs((trap_var-var)-trap_excess) < 1e-12

    # Re-evaluate the saved field samples only. ROI keeps its original volume
    # quadrature; uniform radial weighting is exclusively the thickness penalty.
    field = np.load(source/FINE/'field_192.npz')
    w = field['weight_mm3']/field['weight_mm3'].sum()
    b = np.hypot(field['Br_T'], field['Bz_T'])
    C = fine['metrics']['192']['center_T']
    dz = field['z_mm']*.001-conditions['H_mm']*.001
    X = np.column_stack([np.ones(len(w)), dz])
    coef = np.linalg.solve(X.T@(w[:, None]*X), X.T@(w*b))
    e = b-X@coef
    J_recomputed = float(1e8*(w@e**2)/C**2)
    rms_recomputed = 100*math.sqrt(J_recomputed)
    rms = fine['metrics']['192']['rms_ppm']
    JB = (rms/100)**2
    comparison = next(row for row in summary['comparison'] if row['material'] == 'sensors2024')
    assert fine['material']['steel_override']['id'] == 'sensors2024'
    assert abs(rms-comparison['candidate_rms_ppm']) < 1e-12
    assert abs(rms_recomputed-rms) < 1e-7
    assert np.max(abs(b-field['Bmag_T'])) < 1e-15
    assert abs(opt['final']['J']-(opt['final']['rms_ppm']/100)**2) < 1e-14
    objective_code = (source/'shape_adjoint.py').read_text(encoding='utf-8')
    assert 'J=1e8*(self.w@e**2)/C**2' in objective_code
    assert "lambda p:evaluate(p)['J']" in (source/'optimize_small.py').read_text(encoding='utf-8')
    lambda_equal = JB/Jt
    JB_opt = opt['final']['J']
    gB = np.asarray(station['gradient']['J'])
    low, high = conditions['coefficient_box_mm']
    active_low = np.isclose(p, low, rtol=0, atol=1e-10)
    active_high = np.isclose(p, high, rtol=0, atol=1e-10)
    active = active_low | active_high
    assert int(active.sum()) == 8
    gBnorm, gtnorm = np.linalg.norm(gB), np.linalg.norm(gt)
    recommendations = [.01, .1, .3]
    candidates, optimizer_candidates = [], []
    for fraction in [0., .01, .1, .3, 1., 3.]:
        lam = fraction*lambda_equal
        reg = lam*Jt
        combined = gB+lam*gt
        projected = projected_gradient(combined, p, low, high)
        inward = (active_low & (combined < 0)) | (active_high & (combined > 0))
        candidates.append(dict(
            regularizer_fraction_of_current_JB=fraction,
            regularizer_percent_of_current_JB=100*fraction,
            primary_recommended=fraction in recommendations,
            lambda_dimensionless=lam, J_B=JB, J_t=Jt,
            regularization_value=reg, total_value=JB+reg,
            same_lambda_total_on_saved_optimizer=JB_opt+reg,
            lambda_for_actual_code_J=lam,
            weight_on_raw_Var_mm2_per_mm2=lam,
            weight_on_raw_Var_m2_per_m2=1e6*lam,
            equivalent_weight_for_RMS_ppm_squared_Jt=1e4*lam,
            equivalent_weight_for_relative_residual_MSE_Jt=1e-8*lam,
            regularizer_gradient_L2_per_mm=lam*gtnorm,
            magnetic_gradient_L2_per_mm=gBnorm,
            gradient_L2_ratio_to_saved_magnetic_gradient=lam*gtnorm/gBnorm,
            combined_box_projected_gradient_inf_per_mm=float(abs(projected).max()),
            active_bound_inward_descent_indices_zero_based=';'.join(map(str, np.flatnonzero(inward))),
        ))
        opt_lam = fraction*JB_opt/Jt
        optimizer_candidates.append(dict(
            regularizer_fraction_of_optimizer_JB=fraction, lambda_dimensionless=opt_lam,
            optimizer_J_B=JB_opt, J_t=Jt, regularization_value=opt_lam*Jt,
            total_value=JB_opt+opt_lam*Jt,
        ))
        assert math.isclose(reg, fraction*JB, rel_tol=1e-14, abs_tol=1e-15)

    gradients = []
    for j in range(10):
        row = dict(index_zero_based=j, coefficient_mm=p[j],
                   bound='lower' if active_low[j] else 'upper' if active_high[j] else 'free',
                   magnetic_J_gradient_per_mm=gB[j], thickness_Jt_gradient_per_mm=gt[j])
        for fraction in recommendations:
            lam = fraction*lambda_equal
            row[f'reg_gradient_{100*fraction:g}percent_per_mm'] = lam*gt[j]
            row[f'total_gradient_{100*fraction:g}percent_per_mm'] = gB[j]+lam*gt[j]
        gradients.append(row)
    comparisons = [
        dict(method='exact_piecewise_linear_integral_dr_over_R', mean_mm=mean,
             variance_mm2=var, std_mm=math.sqrt(var), mean_difference_mm=0., variance_difference_mm2=0.,
             endpoint_weight='1/96 each for mean; consistent segment quadratic integral for variance'),
        dict(method='simple_mean_of_49_vertices', mean_mm=uniform_mean,
             variance_mm2=uniform_var, std_mm=math.sqrt(uniform_var),
             mean_difference_mm=uniform_mean-mean, variance_difference_mm2=uniform_var-var,
             endpoint_weight='1/49 each; interior weights also 1/49; population variance ddof=0'),
        dict(method='trapezoidal_nodal_squared_residuals', mean_mm=mean,
             variance_mm2=trap_var, std_mm=math.sqrt(trap_var), mean_difference_mm=0.,
             variance_difference_mm2=trap_var-var,
             endpoint_weight='1/96 each; interior 1/48; square is quadratic so this variance is not exact'),
    ]
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output/'lambda_candidates.csv', candidates)
    write_csv(output/'optimizer_mesh_calibration.csv', optimizer_candidates)
    write_csv(output/'gradient_comparison.csv', gradients)
    write_csv(output/'integration_comparison.csv', comparisons)
    write_csv(output/'physical_thickness_profile.csv', [
        dict(radius_mm=float(ri), front_z_mm=float(fi), back_z_mm=float(bi), thickness_mm=float(ti))
        for ri, fi, bi, ti in zip(r, front, back, t)])
    magnetic = dict(material='sensors2024 / No.45 steel', rms_ppm=rms, J_B=JB,
                    center_T=C, gradient_T_m=fine['metrics']['192']['gradient_T_m'],
                    field_rms_T=fine['metrics']['192']['rms_T'],
                    mesh_h_factor=fine['h_factor'], order=fine['order'],
                    ROI_points=len(w), ROI_n=192, L_m=fine['L_m'], nonlinear_tol=fine['tol'])
    outcome = dict(
        condition='D100 / H25 / baseline T8 / coefficient box +/-4.5 mm / No.45 steel',
        thickness=stats, J_t=Jt, magnetic=magnetic, lambda_equal=lambda_equal,
        primary_recommended_lambdas=[lambda_equal*f for f in recommendations],
        optimizer_mesh=dict(rms_ppm=opt['final']['rms_ppm'], J_B=JB_opt,
                            lambda_equal=JB_opt/Jt,
                            relative_weight_difference_to_fine=JB_opt/JB-1,
                            h=opt['settings']['h'], order=opt['settings']['order'], n=opt['settings']['n']),
        gradient=dict(saved_magnetic_L2_per_mm=float(gBnorm), thickness_L2_per_mm=float(gtnorm),
                      saved_box_projected_inf_per_mm=float(abs(projected_gradient(gB,p,low,high)).max()),
                      cosine=float(np.dot(gB,gt)/(gBnorm*gtnorm)),
                      source='study/final_stationarity.json; archived h=1/order=3/n24 adjoint, not fine-field adjoint',
                      active_bound_count=int(active.sum()), active_lower_indices=np.flatnonzero(active_low).tolist(),
                      active_upper_indices=np.flatnonzero(active_high).tolist(),
                      free_indices=np.flatnonzero(~active).tolist()),
        normalization=dict(
            magnetic='J_B = 1e8 * sum(normalized_ROI_weights * e_T**2) / center_T**2 = (RMS_ppm/100)**2',
            thickness='J_t = (1/R) integral_0^R (front-back-mean)**2 dr / (1 mm)**2',
            actual_code_equivalent_weight='lambda_code = lambda; exactly the same normalization',
            raw_thickness_mm2='coefficient = lambda [mm^-2]',
            raw_thickness_m2='coefficient = 1e6*lambda [m^-2]',
            raw_squared_ppm_objective='multiply the entire total objective by 1e4: weight = 1e4*lambda on J_t',
            relative_residual_MSE='multiply the entire total by 1e-8: weight = 1e-8*lambda on J_t',
            unsquared_RMS='Replacing squared RMS by RMS is not a constant rescaling; no global constant equivalent weight'),
        candidates=candidates,
        limitations=[
            'Value-scale calibration at a fixed existing shape; no prediction of optimized RMS or shape changes.',
            'No FEM solve or new optimization. Existing ROI volume quadrature is unchanged; only the thickness regularizer uses uniform dr.',
            'Eight of ten coefficients are at the experimental box bounds; full-gradient norm ratios are not constrained optimality or effect-size predictions.',
            'Variance does not penalize a uniform change of thickness mean. Current fixed outer thickness=8 mm restricts a uniform shift within this parameterization.',
            'A common deformation of both surfaces cancels in front-back. Current model keeps the back fixed, but variance alone would not suppress this mode if both surfaces were variable.',
            'Thickness variance is not a slope or curvature penalty, and does not independently suppress high-frequency geometry.',
            'SHAPE_GRADIENT_NEXT_STAGE.json contains legacy D80/T5 prose; only its verified knots/render_u are reused, with actual D100/T8 profile and conditions authoritative.',
        ], source_sha256=source_hashes,
        environment=dict(python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__),
    )
    checks = dict(
        analytic_self_checks=self_checks(),
        physical_profile_reconstruction_max_error_mm=float(abs(M@p-front).max()),
        gauss_mean_error_mm=gauss_mean-mean, gauss_variance_error_mm2=gauss_var-var,
        mass_matrix_variance_error_mm2=float(t@V@t-var),
        mm_to_m_variance_relative_error=float(si['variance_mm2']*1e6/var-1),
        trapezoid_square_excess_mm2=trap_excess,
        thickness_gradient_central_difference_checks=fd_errors,
        nodal_uniform_shift_gradient_sum_per_mm=float(nodal_gradient.sum()),
        parameter_hessian_min_eigenvalue_per_mm2=float(np.linalg.eigvalsh(hessian).min()),
        recomputed_saved_field_rms_ppm=rms_recomputed, saved_rms_ppm=rms,
        saved_field_rms_difference_ppm=rms_recomputed-rms,
        original_code_objective_matches_proposed_normalization=True,
        requested_fractions_verified=True, new_FEM_solves=0, new_optimization_runs=0,
        source_files_unchanged=all(sha(source/f)==h for f,h in source_hashes.items()),
        calculation_wall_s=time.perf_counter()-start,
    )
    assert checks['source_files_unchanged']
    write_json(output/'calibration_summary.json', outcome)
    write_json(output/'verification.json', checks)
    write_csv(output/'thickness_and_field_summary.csv', [dict(
        **stats, J_t=Jt, RMS_ppm=rms, J_B=JB, lambda_equal=lambda_equal,
        center_T=C, magnetic_gradient_T_m=magnetic['gradient_T_m'])])
    lines = [
        'H25 厚み分散の正則化重み校正',
        '',
        '対象: D100 / H25 / 初期厚さ8 mm / 係数探索範囲±4.5 mm / 主材No.45 steel (sensors2024)。',
        '保存済み最終解だけを使用。新しいFEM解析・磁極最適化は実行していない。',
        '',
        '1. 実形状と厳密積分',
        '半径R=50 mm。上面は保存された49頂点を48線分で結び、下面はz=-8 mm。t=上面-下面。',
        '面積重み2πrや係数の分散を使わず、dr/Rで均等に評価する。',
        'h_i=r_(i+1)-r_i, mean=Σ h_i(t_i+t_(i+1))/(2R)。',
        'd_i=t_i-mean, Var=Σ h_i(d_i²+d_i*d_(i+1)+d_(i+1)²)/(3R)。',
        f'平均={mean:.12g} mm、標準偏差={math.sqrt(var):.12g} mm、分散={var:.12g} mm²。',
        f'最小={t.min():.12g} mm、最大={t.max():.12g} mm。J_t=Var/(1 mm)²={Jt:.12g}。',
        f'49点の単純平均は{uniform_mean:.12g} mm、母分散は{uniform_var:.12g} mm²。',
        f'厳密積分との差は平均{uniform_mean-mean:+.12g} mm、分散{uniform_var-var:+.12g} mm²。',
        '単純平均の各端点重みは1/49。厳密平均の台形重みは端点各1/96、内部各1/48。',
        f'二乗残差の台形則は厳密分散を{trap_excess:.12g} mm²過大評価するため、分散には区間内交差項を使う。',
        '',
        '2. 磁場項と既存コードとの整合',
        f'主表は精密再評価h=.25/order4/n192: RMS={rms:.12g} ppm、J_B={JB:.12g}。',
        '既存のROI体積積分重みで|B|を高さの一次関数へ最小二乗回帰し、残差を候補中心|B|で正規化。',
        'shape_adjoint.py の J=1e8*Σ(w*e²)/C² は、提案の(RMS_ppm/100)²と同一。元コードへ追加するλは換算不要。',
        '形状項だけdr/Rとし、磁場側ROIの体積積分重みは変更しない。',
        'J_total=J_B+λJ_t。λは無次元。生のVar[mm²]への係数はλ mm^-2、Var[m²]なら10^6λ m^-2。',
        'もし磁場項をRMS_ppm²へ変換するなら全目的を10^4倍し、J_tの重みも10^4λ。',
        '相対残差の二乗平均(RMS_ppm/10^6)²なら全目的を10^-8倍し、重みは10^-8λ。',
        '二乗を外したRMSへの変更は一定倍率の変換ではなく、単一の大域的等価λはない。',
        f'保存済み最適化メッシュh=1/order3/n24はRMS={opt["final"]["rms_ppm"]:.12g} ppm、J={JB_opt:.12g}。',
        f'その値だけで再校正したλ_equal={JB_opt/Jt:.12g}は、精密値の校正より{100*(JB_opt/JB-1):.8g}%大きい。別CSVに併記。',
        '',
        '3. 候補（現在の形状での値）',
        f'λ_equal=J_B/J_t={lambda_equal:.12g}。',
        '比率[%], λ, λJ_t, J_total, 主推奨',
    ]
    for row in candidates:
        lines.append(f'{row["regularizer_percent_of_current_JB"]:g}, {row["lambda_dimensionless"]:.12g}, {row["regularization_value"]:.12g}, {row["total_value"]:.12g}, {"yes" if row["primary_recommended"] else "no"}')
    lines += [
        '主推奨は1%・10%・30%の3点。保存勾配とのL2比が約0.033・0.326・0.978になる範囲を選んだ。',
        '100%・300%は強い重みの比較候補として残す。推奨値は試行範囲の候補で、形状やRMSの改善を保証しない。',
        '',
        '4. 保存済み勾配による補足',
        '厚み項の勾配は49頂点の区分線形積分から解析的に計算し、実際の49×10写像で係数へ戻した。',
        '磁場勾配はstudy/final_stationarity.jsonの既存随伴値。精密メッシュの勾配とは区別する。',
        f'||grad J_B||2={gBnorm:.12g}/mm、||grad J_t||2={gtnorm:.12g}/mm。',
        f'元の箱制約への射影勾配∞ノルム={outcome["gradient"]["saved_box_projected_inf_per_mm"]:.12g}/mm。',
        '10係数中8係数が±4.5 mmの境界にある。自由係数は0始まりのp1,p3。',
        '全勾配の比は係数の尺度に依存し、拘束下での変化量や最適化後の結果を予測しない。',
        '',
        '5. 限界',
        '本結果は目的関数の値スケール校正であり、最適化後RMS・形状変化の予測ではない。',
        '平均厚み罰則、傾斜罰則、曲率罰則は追加していない。厚み分散は傾斜・曲率や微細な振動を直接制限しない。',
        '一様な厚み増減に対して分散は不変。現パラメータ化では外周厚8 mm固定のため完全な一様増減は制限される。',
        '上下面に共通の変形を加えても厚み差は不変。現モデルの下面は固定だが、両面を変える場合にこの項だけでは共通変形を抑えない。',
        '旧SHAPE_GRADIENT_NEXT_STAGE.jsonの説明文にはD80/T5が残る。今回は一致確認した節点・ノットだけを使用し、寸法は現行conditionsと実形状CSVを正とした。',
        '',
        '6. 検証と再計算',
        '2点Gauss積分、整合質量行列、非等間隔線形関数の解析解、区間分割不変性、mm/m換算、厚み項の中心差分で検証。',
        '保存済み36864点の磁場から磁場目的を再計算し一致確認。FEMの再計算は不要。',
        '必要環境: Python 3.11+, NumPy, SciPy。NGSolveは不要。',
        '再計算: python calibrate_thickness_regularization.py --output recomputed_results',
        '既定入力は同フォルダのsource_snapshot。元プロジェクトがなくても再計算できる。',
        'lambda_candidates.csvが主表、optimizer_mesh_calibration.csvが最適化メッシュ値基準、gradient_comparison.csvが係数勾配。',
    ]
    (output/'README_ja.txt').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    return outcome, checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture-source', type=Path)
    parser.add_argument('--source', type=Path, default=ROOT/'source_snapshot')
    parser.add_argument('--output', type=Path, default=ROOT/'results')
    args = parser.parse_args()
    capture_start = time.perf_counter()
    original_inventory = None
    if args.capture_source:
        original = args.capture_source.resolve()
        if args.source.exists():
            raise FileExistsError('Do not overwrite an existing input snapshot')
        if args.source.resolve().is_relative_to(original) or args.output.resolve().is_relative_to(original):
            raise ValueError('All new artifacts must be outside the original project')
        original_inventory = inventory(original)
        for rel in SOURCES:
            destination = args.source/rel
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original/rel, destination)
            assert sha(destination) == original_inventory[rel]
        write_json(ROOT/'source_capture.json', dict(
            captured_utc=datetime.now(timezone.utc).isoformat(), original=str(original),
            original_inventory_sha256=original_inventory, snapshot_files=SOURCES,
            capture_and_inventory_wall_s=time.perf_counter()-capture_start))
    outcome, checks = calibrate(args.source.resolve(), args.output.resolve())
    if original_inventory is not None:
        final_inventory = inventory(original)
        assert final_inventory == original_inventory, 'Original project changed during calibration'
        check = dict(original_project=str(original), original_file_count=len(original_inventory),
                     all_original_file_hashes_unchanged=True, exact_file_set_unchanged=True)
        write_json(ROOT/'original_preservation.json', check)
    print(json.dumps(dict(thickness=outcome['thickness'], magnetic=outcome['magnetic'],
                          J_t=outcome['J_t'], lambda_equal=outcome['lambda_equal'],
                          recommendations=outcome['primary_recommended_lambdas'],
                          verification=checks), indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
