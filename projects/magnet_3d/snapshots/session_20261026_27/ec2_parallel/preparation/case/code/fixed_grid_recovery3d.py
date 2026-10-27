"""Diagnostic extension of the original transverse-polynomial/axial-spline recovery.

All world-space samples stay fixed while height changes. Odd transverse terms
are retained: no symmetry or zero transverse gradients are imposed.
"""
import numpy as np
from scipy.interpolate import make_lsq_spline

class FixedGridRecovery:
    def __init__(self,values,zs,halfwidth_mm=.8,n=9,degree=4,knot_mm=.5):
        self.zs=np.asarray(zs);self.halfwidth=halfwidth_mm
        q=np.linspace(-1,1,n);X,Y=np.meshgrid(q,q,indexing='ij')
        self.powers=[(i,j) for i in range(degree+1) for j in range(degree+1-i)]
        design=np.column_stack([(X.ravel()**i)*(Y.ravel()**j) for i,j in self.powers])
        values=np.asarray(values).reshape(n*n,len(zs)*3)
        coeff,_,rank,_=np.linalg.lstsq(design,values,rcond=None)
        if rank!=len(self.powers):raise RuntimeError('Rank-deficient transverse recovery')
        self.rms=float(np.sqrt(np.mean((design@coeff-values)**2)))
        axial=coeff.reshape(len(self.powers),len(zs),3).transpose(1,0,2)
        lo,hi=float(zs[0]),float(zs[-1]);knots=np.r_[np.repeat(lo,6),np.arange(lo+knot_mm,hi-.00001,knot_mm),np.repeat(hi,6)]
        self.spline=make_lsq_spline(self.zs,axial,knots,k=5)
        self.index={v:i for i,v in enumerate(self.powers)}
        self.sample_shape=[n,n,len(zs),3]

    def evaluate_axis(self,z_mm):
        if not self.zs[0]<=z_mm<=self.zs[-1]:raise ValueError('Outside fixed recovery range')
        c=self.spline(z_mm);dz=self.spline(z_mm,nu=1);dzz=self.spline(z_mm,nu=2)
        r=self.halfwidth;idx=self.index;b=c[idx[(0,0)]];bn=np.linalg.norm(b)
        if bn<1e-12:raise ValueError('Undefined norm derivative near field reversal')
        first=np.array([c[idx[(1,0)]]/r,c[idx[(0,1)]]/r,dz[idx[(0,0)]]])
        second=np.zeros((3,3,3))
        second[0,0]=2*c[idx[(2,0)]]/r**2;second[1,1]=2*c[idx[(0,2)]]/r**2
        second[0,1]=second[1,0]=c[idx[(1,1)]]/r**2
        second[0,2]=second[2,0]=dz[idx[(1,0)]]/r
        second[1,2]=second[2,1]=dz[idx[(0,1)]]/r
        second[2,2]=dzz[idx[(0,0)]]
        dot=first@b;g=dot/bn
        h=(first@first.T+np.einsum('ijk,k->ij',second,b))/bn-np.outer(dot,dot)/bn**3
        return {'z_mm':float(z_mm),'Bxyz_T':b.tolist(),'Bnorm_mT':float(bn*1000),
            'gradient_uT_per_mm':(g*1e6).tolist(),'Hessian_uT_per_mm2':(h*1e6).tolist(),
            'height_coordinate_Jacobian_uT_per_mm':(h[:,2]*1e7).tolist()}

def fixed_grid_points(zs,halfwidth_mm=.8,n=9):
    q=np.linspace(-halfwidth_mm,halfwidth_mm,n);X,Y,Z=np.meshgrid(q,q,zs,indexing='ij')
    return np.column_stack([X.ravel(),Y.ravel(),Z.ravel()])
