"""Exact area-weighted relative variance, with no detrending or denominator clip."""
import numpy as np

def value_and_derivative(B,weights,dB=None):
    B=np.asarray(B,dtype=float);w=np.asarray(weights,dtype=float)
    if not np.all(np.isfinite(B)) or not np.all(np.isfinite(w)):
        raise FloatingPointError('Non-finite ROI field/weight')
    if B.shape!=w.shape+(2,) or np.any(w<0) or abs(float(w.sum())-1)>1e-12:
        raise ValueError('Planar vectors and normalized area weights required')
    mag=np.linalg.norm(B,axis=-1);mean=float(np.sum(w*mag))
    if not np.isfinite(mean) or mean<=0 or mean*mean==0:
        raise FloatingPointError('Undefined relative variance: zero/non-finite/underflowing mean; no clipping or penalty applied')
    residual=mag-mean;var=float(np.sum(w*residual**2));J=var/mean**2
    if not np.isfinite(J):raise FloatingPointError('Non-finite relative variance')
    metric=dict(mean_B_T=mean,RMS_T=float(np.sqrt(var)),RMS_ppm=float(np.sqrt(J)*1e6),
        relative_variance=J,linear_trend_removed=False,physical_mean_field_lower_bound=None,
        denominator_clipped=False,min_point_B_T=float(mag.min()))
    if dB is None:return J,metric
    dB=np.asarray(dB,dtype=float)
    if np.any(mag==0):
        raise FloatingPointError('A zero |B| quadrature point makes the chosen norm derivative undefined')
    db=np.sum(B*dB,axis=-1)/mag
    dmean=float(np.sum(w*db))
    derivative=2*float(np.sum(w*residual*db))/mean**2-2*var*dmean/mean**3
    if not np.isfinite(derivative):raise FloatingPointError('Non-finite objective derivative')
    return J,metric,derivative
