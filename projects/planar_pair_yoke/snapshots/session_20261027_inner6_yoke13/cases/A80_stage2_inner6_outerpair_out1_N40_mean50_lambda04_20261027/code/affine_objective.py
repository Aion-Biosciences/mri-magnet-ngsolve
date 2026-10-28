"""Weighted affine projection of |B|, SI slopes and exact directional derivative."""
import numpy as np

def value_and_derivative(B,weights,dB=None,*,coordinates_mm,center_mm,slope_weight):
    B=np.asarray(B,float);w=np.asarray(weights,float);xy=np.asarray(coordinates_mm,float)
    if B.shape!=w.shape+(2,) or xy.shape!=B.shape or np.any(w<0) or abs(w.sum()-1)>1e-12:
        raise ValueError('Planar vectors, coordinates and normalized nonnegative weights required')
    if not all(np.all(np.isfinite(v)) for v in (B,w,xy)) or not 0<=slope_weight<=1:
        raise ValueError('Finite inputs and lambda in [0,1] required')
    b=np.linalg.norm(B,axis=-1);mu=float(np.sum(w*b))
    if mu<=0 or not np.isfinite(mu) or mu*mu==0:raise FloatingPointError('Undefined zero mean; no denominator clip')
    u=(xy-np.asarray(center_mm))*.001
    uc=np.sum(w[...,None]*u,axis=tuple(range(w.ndim)));u=u-uc
    flat=u.reshape(-1,2);wf=w.ravel();v=b-mu
    G=flat.T@(wf[:,None]*flat)
    g=np.linalg.solve(G,flat.T@(wf*v.ravel()))
    s=u@g;r=v-s;rv=float(np.sum(w*r*r));sv=float(np.sum(w*s*s));tv=float(np.sum(w*v*v))
    N=rv+slope_weight*sv;J=N/mu**2
    metric=dict(mean_B_T=mu,RMS_T=float(np.sqrt(tv)),RMS_ppm=float(np.sqrt(tv)/mu*1e6),
        total_CV_ppm=float(np.sqrt(tv)/mu*1e6),relative_variance=tv/mu**2,
        residual_variance_T2=rv,slope_variance_T2=sv,residual_RMS_ppm=float(np.sqrt(rv)/mu*1e6),
        slope_RMS_ppm=float(np.sqrt(sv)/mu*1e6),weighted_objective=J,weighted_RMS_ppm=float(np.sqrt(J)*1e6),
        gx_T_per_m=float(g[0]),gz_T_per_m=float(g[1]),affine_fit_at_ROI_center_T=float(mu-uc@g),
        slope_weight=float(slope_weight),linear_trend_removed=True,physical_mean_field_lower_bound=None,
        denominator_clipped=False,min_point_B_T=float(b.min()),projection_variance_identity_error_T2=rv+sv-tv)
    if dB is None:return J,metric
    dB=np.asarray(dB,float)
    if dB.shape!=B.shape or not np.all(np.isfinite(dB)):raise ValueError('Invalid field direction')
    if np.any(b==0):raise FloatingPointError('Norm derivative undefined at zero field point')
    db=np.sum(B*dB,axis=-1)/b;dm=float(np.sum(w*db))
    dJ=2*float(np.sum(w*(r+slope_weight*s)*db))/mu**2-2*N*dm/mu**3
    if not np.isfinite(dJ):raise FloatingPointError('Nonfinite objective derivative')
    return J,metric,dJ
