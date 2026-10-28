"""Uniform-area |B| metrics; the linear spatial trend is never removed."""
import numpy as np
from numpy.polynomial.legendre import leggauss

def quadrature(roi,nx=100,nz=50,nradius=50,nangle=200):
    if roi['shape'] not in ('ellipse','rectangle'):
        raise ValueError('ROI shape must be confirmed before evaluation')
    if roi.get('remove_linear_trend',False) and roi.get('objective_type')!='affine_residual_plus_weighted_slope':
        raise ValueError('Linear detrending is not allowed')
    cx,cz=roi['center_mm'];a=roi['width_mm']/2;b=roi['thickness_mm']/2
    if a<=0 or b<=0:raise ValueError('Positive ROI dimensions required')
    if roi['shape']=='rectangle':
        x,wx=leggauss(nx);z,wz=leggauss(nz)
        xx,zz=np.meshgrid(cx+a*x,cz+b*z);weights=np.outer(wz,wx)/4
    else:
        # t=r^2 makes the normalized ellipse area weight uniform in t and angle.
        t,w=leggauss(nradius);t=(t+1)/2;w=w/2
        phi=2*np.pi*np.arange(nangle)/nangle
        xx=cx+a*np.sqrt(t)[:,None]*np.cos(phi)[None,:]
        zz=cz+b*np.sqrt(t)[:,None]*np.sin(phi)[None,:]
        weights=np.broadcast_to(w[:,None]/nangle,xx.shape)
    return xx,zz,weights

def metrics_from_vectors(vectors,weights,center_vector):
    vectors=np.asarray(vectors,dtype=float);weights=np.asarray(weights,dtype=float)
    center=np.asarray(center_vector,dtype=float)
    if vectors.shape!=weights.shape+(2,) or center.shape!=(2,):
        raise ValueError('Expected planar Bx/Bz vectors and matching area weights')
    if not np.all(np.isfinite(vectors)) or not np.all(np.isfinite(center)):
        raise ValueError('Finite field values required')
    if np.any(weights<0) or not np.isclose(weights.sum(),1.,rtol=0,atol=1e-12):
        raise ValueError('Weights must be normalized positive physical area weights')
    mag=np.linalg.norm(vectors,axis=-1);mean=float(np.sum(weights*mag))
    if mean<=1e-15:raise ValueError('Mean field too small for ppm normalization')
    residual=mag-mean;variance=float(np.sum(weights*residual**2))
    ppm=residual/mean*1e6
    return dict(center_Bx_T=float(center[0]),center_Bz_T=float(center[1]),
        center_Bmag_T=float(np.linalg.norm(center)),ROI_mean_Bmag_T=mean,
        ROI_RMS_T=float(np.sqrt(variance)),ROI_RMS_mean_ppm=float(np.sqrt(variance)/mean*1e6),
        objective_variance_over_mean_squared=variance/mean**2,
        ppm_min=float(ppm.min()),ppm_max=float(ppm.max()),linear_trend_removed=False,
        evaluation_points=int(mag.size)),ppm

def evaluate(field,roi):
    x,z,w=quadrature(roi)
    return metrics_from_vectors(field(x,z),w,field(*roi['center_mm']))
