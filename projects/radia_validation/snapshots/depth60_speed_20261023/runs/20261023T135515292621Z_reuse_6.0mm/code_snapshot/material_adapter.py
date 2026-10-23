"""Process-local Radia energy-material adapter of authoritative H(B).

Does not alter site-packages or source project. H(M) is inverse of
M(B)=B/mu0-H(B), represented by Hermite polynomials with exact slopes.
Its antiderivative provides the consistent energy. The adapter is required
because Radia 5.3.3 public bh_table resamples/refits a different law.
"""
import numpy as np
from scipy.interpolate import CubicHermiteSpline
from material_law import SteelLaw,MU0

class Adapter:
    def __init__(self):
        self.law=SteelLaw('ma2015','vacuum_c1',.05)
        breaks=np.r_[self.law.bh[:,0],np.linspace(1.92,2.55,32)]
        b=np.unique(np.concatenate([np.linspace(a,c,17) for a,c in zip(breaks[:-1],breaks[1:])]))
        for k in range(16):
            h=self.law.evaluate(b);m=b/MU0-h;s=self.law.evaluate(b,1);s=s/(1/MU0-s)
            if not np.all(np.diff(m)>0):raise RuntimeError('Inverse M grid is not monotone')
            curve=CubicHermiteSpline(m,h,s)
            bt=(b[:-1,None]+np.diff(b)[:,None]*np.array([.125,.25,.5,.75,.875])).ravel()
            ht=self.law.evaluate(bt);mt=bt/MU0-ht;pred=curve(mt)
            exact=self.law.evaluate(bt,1);exact=exact/(1/MU0-exact)
            err=np.abs((pred-ht)*MU0).reshape(-1,5).max(axis=1)
            derr=np.abs(curve(mt,1)/exact-1).reshape(-1,5).max(axis=1)
            bad=(err>2e-10)|(derr>2e-5)
            if not bad.any():break
            b=np.sort(np.r_[b,(b[:-1]+np.diff(b)/2)[bad]])
        else:raise RuntimeError('Material inverse refinement limit')
        self.curve=curve;self.energy=curve.antiderivative();self.cap=float(m[-1]);self.last=float(h[-1]);self.slope=float(s[-1]);self.calls=0
        self.max_observed_M=0.;self.over_cap_count=0
        self.table=np.c_[h,b]
        self.metadata={'authoritative':'ma2015 PCHIP H(B), original vacuum_c1 tail delta=0.05T','method':'adaptive Hermite H(M), exact derivative and polynomial antiderivative','knots':len(m),'adaptation_rounds':k,'max_test_equivalent_B_error_T':float(np.abs((pred-ht)*MU0).max()),'max_test_dH_dM_relative_error':float(np.abs(curve(mt,1)/exact-1).max()),'domain_B_max_T':float(b[-1]),'domain_M_max_A_m':self.cap,'outside_domain':'tangent linear extension for Newton trial safeguarding; accepted final state must stay below domain cap','package_files_modified':False}
    def fields(self,x):
        x=np.asarray(x,float);self.max_observed_M=max(self.max_observed_M,float(x.max(initial=0)));self.over_cap_count+=int(np.sum(x>self.cap))
        c=np.minimum(x,self.cap);h=self.curve(c);d=self.curve(c,1)
        h=np.where(x>self.cap,self.last+self.slope*(x-self.cap),h);d=np.where(x>self.cap,self.slope,d)
        sec=np.divide(h,x,out=np.full_like(x,float(self.curve(0,1))),where=x>0)
        return sec,d
    def energy_value(self,x):
        x=np.asarray(x,float);dx=np.maximum(x-self.cap,0)
        return self.energy(np.minimum(x,self.cap))-self.energy(0)+self.last*dx+.5*self.slope*dx**2
    def install(self):
        import radia.vim._nonlinear as mod
        def factory(H,B):
            self.calls+=1
            if not np.allclose(np.c_[H,B],self.table,rtol=0,atol=0):raise RuntimeError('Unexpected table in law adapter')
            return self.fields,self.energy_value,self.cap
        mod._bh_inverse_funcs=factory

