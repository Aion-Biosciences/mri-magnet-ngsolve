"""Exact uniform-radius thickness variance and a nonintrusive objective adapter."""
import numpy as np

class RadialThicknessVariance:
    def __init__(self,r_mm,M,back_z_mm=-8.):
        self.r=np.asarray(r_mm,float);self.M=np.asarray(M,float);self.back=float(back_z_mm)
        if self.r[0]!=0 or np.any(np.diff(self.r)<=0):raise ValueError('Invalid radial coordinates')
        if self.M.shape!=(len(self.r),10):raise ValueError('Expected actual 49-by-10 face map')
        self.q=np.zeros(len(self.r));self.Q=np.zeros((len(self.r),len(self.r)))
        for i,h in enumerate(np.diff(self.r)):
            self.q[i:i+2]+=h/(2*self.r[-1]);self.Q[i:i+2,i:i+2]+=h/(6*self.r[-1])*np.array([[2.,1.],[1.,2.]])
    def evaluate(self,p):
        p=np.asarray(p,float);t=self.M@p-self.back;mean=float(self.q@t);d=t-mean
        # Centered form avoids cancellation and integrates the actual straight lines.
        variance=float(d@self.Q@d);gradient=2*self.M.T@self.Q@d
        return {'J_t':variance,'thickness_mean_mm':mean,'thickness_std_mm':float(np.sqrt(max(variance,0))),
                'thickness_variance_mm2':variance,'min_thickness_mm':float(t.min()),'max_thickness_mm':float(t.max()),
                'center_thickness_mm':float(t[0]),'outer_thickness_mm':float(t[-1])},gradient

class RegularizedModel:
    """Keep base.metrics['J'] magnetic-only for its center-normalized adjoint.

    The optimizer receives J_total through this adapter; RMS remains magnetic.
    Existing geometry/solver/safety/gradient-constraint behavior is delegated.
    """
    def __init__(self,base,weight):
        if not np.isfinite(weight) or weight<0:raise ValueError('Invalid fixed lambda')
        self.base=base;self.weight=float(weight)
        self.regularizer=RadialThicknessVariance(base.radius_mm*base.u49,base.M49,base.back_z_mm)
    def __getattr__(self,name):return getattr(self.base,name)
    def solve(self,p,**kwargs):
        magnetic=self.base.solve(p,**kwargs);shape,_=self.regularizer.evaluate(p)
        self.current=np.asarray(p,float).copy();self.magnetic_metrics=magnetic.copy()
        self.metrics={**magnetic,**shape,'J_B':magnetic['J'],'lambda':self.weight,
                      'J_regularization':self.weight*shape['J_t'],'J':magnetic['J']+self.weight*shape['J_t']}
        self.metrics['J_total']=self.metrics['J']
        return self.metrics.copy()
    def adjoints(self):
        magnetic,timing=self.base.adjoints();_,gt=self.regularizer.evaluate(self.current)
        gb=np.asarray(magnetic['J']);combined={**magnetic,'J_B':gb.tolist(),'J_t':gt.tolist(),
                    'J':(gb+self.weight*gt).tolist()}
        self.last_gradients=combined
        return combined,{**timing,'regularization_gradient':'analytic exact radial line integral, per mm','fixed_lambda':self.weight}
