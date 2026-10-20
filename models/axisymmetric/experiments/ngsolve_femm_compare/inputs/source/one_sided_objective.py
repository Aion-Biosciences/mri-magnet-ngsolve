"""Volume affine |B| objective with a fixed field scale and explicit direction."""
from __future__ import annotations
import math
import numpy as np

def affine_objective(z,w,br,bz,center_z_mm,field_scale_T,lambda_slope):
    if lambda_slope is None:raise ValueError('Slope weight lambda is not confirmed')
    if not math.isfinite(lambda_slope) or lambda_slope<0:raise ValueError('lambda must be finite and nonnegative')
    if not math.isfinite(field_scale_T) or field_scale_T<=0:raise ValueError('Fixed normalization scale must be positive')
    z,w,br,bz=[np.asarray(v,dtype=float) for v in (z,w,br,bz)]
    if len({v.shape for v in (z,w,br,bz)})!=1 or any(v.ndim!=1 or not np.isfinite(v).all() for v in (z,w,br,bz)) or np.any(w<=0):raise ValueError('Invalid volume data')
    wn=w/w.sum();dz=z-center_z_mm;bm=np.hypot(br,bz);x=np.c_[np.ones(len(z)),dz]
    b,g=np.linalg.lstsq(x*np.sqrt(wn[:,None]),bm*np.sqrt(wn),rcond=None)[0]
    residual=bm-x@np.array([b,g]);r2=float(wn@residual**2);varz=float(wn@(dz-wn@dz)**2)
    residual_term=r2/field_scale_T**2;slope_term=float(lambda_slope*g*g*varz/field_scale_T**2)
    return {'objective':residual_term+slope_term,'residual_term':residual_term,'slope_term':slope_term,
        'b_T':float(b),'g_T_per_mm':float(g),'g_T_per_m':float(g*1000),'residual_rms_T':math.sqrt(r2),'residual_max_abs_T':float(np.max(abs(residual))),
        'Var_z_mm2':varz,'field_scale_T':field_scale_T,'lambda':lambda_slope,'direction_satisfied':bool(g<=1e-13),'direction_numerical_tolerance_T_per_m':1e-10,
        'direction_constraint_value':float(-g*math.sqrt(varz)/field_scale_T),'field_lower_bound_T':None}
