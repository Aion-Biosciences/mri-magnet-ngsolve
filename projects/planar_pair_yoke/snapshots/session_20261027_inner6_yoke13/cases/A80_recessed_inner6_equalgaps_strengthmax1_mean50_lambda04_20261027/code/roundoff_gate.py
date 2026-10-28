"""Narrow, explicit numerical termination; does not claim strict residual pass."""
import math
CEILING=5e-14
LIMITS=dict(correction_relative=1e-12,ROI_vector_change_relative=5e-12,CV_change_ppm=1e-5,objective_change_relative=5e-11)
def accepted(d):
    residuals=[d['before_relative_residual'],d['corrected_relative_residual']]+d['recomputed_relative_residuals']
    values=residuals+[d[k] for k in LIMITS]
    if not all(math.isfinite(x) and x>=0 for x in values):return False
    if max(residuals)>CEILING or any(d[k]>v for k,v in LIMITS.items()):return False
    # A full Newton correction has ceased to materially reduce residual, and
    # repeated residual evaluations confirm a stationary floating-point floor.
    before=d['before_relative_residual'];repeats=d['recomputed_relative_residuals']
    return bool(len(repeats)>=2 and d['corrected_relative_residual']>=.9*before and max(repeats)-min(repeats)<=.01*max(before,1e-300))
