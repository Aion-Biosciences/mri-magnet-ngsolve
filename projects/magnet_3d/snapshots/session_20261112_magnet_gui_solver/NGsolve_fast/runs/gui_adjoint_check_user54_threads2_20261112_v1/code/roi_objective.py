"""Uniform-volume ellipsoid observation and dimensionless soft-gradient objective."""
import numpy as np


def roi_points(cfg, resolution=None):
    roi = cfg['ROI']
    assert roi['shape'] == 'ellipsoid'
    n, m, k = resolution or roi['volume_quadrature']
    r, wr = np.polynomial.legendre.leggauss(n)
    r, wr = (r + 1) / 2, wr / 2
    u, wu = np.polynomial.legendre.leggauss(m)
    a = 2 * np.pi * np.arange(k) / k
    rr, uu, aa = np.meshgrid(r, u, a, indexing='ij')
    sphere = np.column_stack([(rr*np.sqrt(1-uu*uu)*np.cos(aa)).ravel(),
                              (rr*np.sqrt(1-uu*uu)*np.sin(aa)).ravel(), (rr*uu).ravel()])
    axes = np.asarray(roi['full_dimensions_xyz_mm']) / 2
    points = sphere * axes + np.asarray(roi['center_xyz_mm'])
    weights = np.broadcast_to((wr*r*r)[:, None, None]*wu[None, :, None]*2*np.pi/k,
                              (n, m, k)).ravel().copy()*np.prod(axes)
    return points, weights


def values_and_derivative(B, w, points_mm, objective):
    B = np.asarray(B, dtype=float)
    w = np.asarray(w, dtype=float); w = w/w.sum()
    p = np.asarray(points_mm, dtype=float)*.001
    p = p-w@p
    magnitude = np.linalg.norm(B, axis=1)
    mu = float(w@magnitude)
    assert mu > 0 and magnitude.min() > 0 and np.isfinite(B).all()
    covariance = p.T@(w[:, None]*p)
    g = np.linalg.solve(covariance, p.T@(w*magnitude))
    slope = p@g
    residual = magnitude-mu-slope
    vr = float(w@(residual*residual)); vs = float(w@(slope*slope))
    vt = float(w@((magnitude-mu)**2))
    lam = float(objective['gradient_weight'])
    target = float(objective['gradient_reference_T_m'])
    assert lam >= 0 and target > 0
    D = vr/mu**2
    G = float(g@g)/target**2
    J = D+lam*G
    dJdm = 2*w*residual/mu**2-2*D*w/mu
    dJdm += (2*lam/target**2)*w*(p@np.linalg.solve(covariance, g))
    assert abs(vr+vs-vt) < 1e-14
    out = dict(J=J, objective_score_ppm=np.sqrt(J)*1e6,
               objective_score_note='sqrt(composite dimensionless J)*1e6; not magnetic-field RMS',
               residual_variance_normalized=D, gradient_penalty_unweighted=G,
               gradient_penalty_weighted=lam*G, gradient_weight=lam,
               gradient_reference_T_m=target, gradient_soft_target_only=True,
               mean_mT=mu*1000, gx_T_m=float(g[0]), gy_T_m=float(g[1]), gz_T_m=float(g[2]),
               gradient_norm_T_m=float(np.linalg.norm(g)),
               ROI_definition='Uniform volume ellipsoid; dimensions and center from actual weighted sample coordinates',
               ROI_full_dimensions_xyz_mm=(2*np.sqrt(5*np.diag(covariance))*1000).tolist(),
               ROI_center_xyz_mm=(w @ np.asarray(points_mm)).tolist(),
               mean_floor_T=.028)
    for key, variance in [('residual', vr), ('slope', vs), ('total', vt)]:
        out[key+'_RMS_ppm'] = np.sqrt(variance)/mu*1e6
        out[key+'_RMS_mT'] = np.sqrt(variance)*1000
    return out, dJdm, w


def analyze(B, w, points_mm, objective):
    return values_and_derivative(B, w, points_mm, objective)[0]
