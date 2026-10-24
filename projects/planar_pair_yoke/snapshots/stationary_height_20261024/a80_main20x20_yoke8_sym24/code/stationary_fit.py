"""Fixed air sampling and linear least-squares recovery of |B| derivatives.

No moving FE point locations: x-polynomial and quintic z-spline coefficients
depend on the state; evaluation height is an analytic spline coordinate.
Derivatives are in T/mm and T/mm^2, not T/m. This recovered field must be
checked against mesh and sampling changes before interpreting stationarity.
"""
import numpy as np
from scipy.interpolate import BSpline
from scipy.optimize import brentq


class StationaryFit:
    def __init__(self, radius=.8, nx=9, dz=.05, knot_step=.5, degree_x=4,z_bounds=(9.,71.)):
        self.radius=radius;self.degree_x=degree_x
        self.x=np.linspace(-radius,radius,nx);lo,hi=z_bounds;self.z=np.linspace(lo,hi,round((hi-lo)/dz)+1)
        self.xx,self.zz=np.meshgrid(self.x,self.z)
        self.x_inverse=np.linalg.pinv(np.polynomial.polynomial.polyvander(self.x/radius,degree_x))
        self.knots=np.r_[[lo]*6,np.arange(lo+knot_step,hi-1e-9,knot_step),[hi]*6]
        matrix=BSpline.design_matrix(self.z,self.knots,5).toarray()
        self.z_inverse=np.linalg.pinv(matrix)

    def coefficients(self, scalar_samples):
        values=np.asarray(scalar_samples)
        if values.shape!=self.xx.shape:raise ValueError('Unexpected sample shape')
        return self.z_inverse @ values @ self.x_inverse.T

    def field_coefficients(self,vectors):
        mag=np.linalg.norm(vectors,axis=-1)
        if not np.all(np.isfinite(mag)) or np.min(mag)<=1e-12:
            raise FloatingPointError('Undefined/ill-conditioned |B| derivative near zero field; no clipping used')
        return self.coefficients(mag),mag

    def evaluate(self,coeff,z):
        spline=BSpline(self.knots,coeff,5)
        value=spline(z);first=spline(z,1);second=spline(z,2)
        return dict(B_fit_T=float(value[0]),gradient_T_per_mm=np.array([value[1]/self.radius,first[0]]),
                    hessian_T_per_mm2=np.array([[2*value[2]/self.radius**2,first[1]/self.radius],[first[1]/self.radius,second[0]]]))

    def roots(self,coeff,low=10.,high=70.):
        spline=BSpline(self.knots,coeff,5);zs=np.linspace(low,high,1601)
        deriv=spline(zs,1)[:,0];roots=[]
        for i in range(len(zs)-1):
            if deriv[i]*deriv[i+1]<0:
                root=brentq(lambda z:float(spline(z,1)[0]),zs[i],zs[i+1],xtol=1e-11)
                if not roots or abs(roots[-1]-root)>1e-5:roots.append(root)
        return roots
