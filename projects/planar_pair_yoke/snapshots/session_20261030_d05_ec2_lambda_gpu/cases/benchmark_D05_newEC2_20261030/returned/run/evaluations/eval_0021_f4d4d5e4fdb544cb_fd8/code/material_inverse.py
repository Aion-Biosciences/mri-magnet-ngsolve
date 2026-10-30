"""Validated numerical inverse of unchanged original H(B), with consistent native AD."""
import sys,json
from pathlib import Path
import numpy as np
from scipy.interpolate import CubicHermiteSpline
import ngsolve as ng
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'inputs_2d'))
from material_law import SteelLaw,MU0
class InverseSteel:
    def __init__(self):
        self.law=SteelLaw('ma2015','vacuum_c1',.05)
        breaks=np.r_[self.law.bh[:,0],np.linspace(1.92,2.31,14),2.5,3.,4.]
        b=np.unique(np.concatenate([np.linspace(a,c,17) for a,c in zip(breaks[:-1],breaks[1:])]))
        for refinement in range(12):
            h=self.law.evaluate(b);sl=1/self.law.evaluate(b,1)
            curve=CubicHermiteSpline(h,b,sl)
            bt=(b[:-1,None]+np.diff(b)[:,None]*np.array([.125,.25,.5,.75,.875])).ravel()
            ht=self.law.evaluate(bt);pred=curve(ht);der=curve(ht,1);exact=1/self.law.evaluate(bt,1)
            err=abs(pred-bt).reshape(-1,5).max(axis=1)
            derr=(abs(der/exact-1)).reshape(-1,5).max(axis=1)
            bad=(err>2e-10)|(derr>2e-5)
            if not np.any(bad):break
            b=np.sort(np.r_[b,(b[:-1]+np.diff(b)/2)[bad]])
        else:raise RuntimeError('Inverse interpolation adaptation did not converge')
        assert np.all(der>0)
        self.h,self.b,self.curve,self.sl=h,b,curve,sl
        knots=[float(h[0])]*4;coef=[]
        for i,w in enumerate(np.diff(h)):
            coef.extend([float(b[i]),float(b[i]+w*sl[i]/3),float(b[i+1]-w*sl[i+1]/3)])
            if i<len(h)-2:knots.extend([float(h[i+1])]*3)
        coef.append(float(b[-1]));knots.extend([float(h[-1])]*4)
        self.native=ng.BSpline(4,knots,coef)
        self.metadata={'law':'Inverse of original ma2015 H(B) PCHIP plus vacuum_c1 tail; inverse approximated with Hermite values and exact derivative, not reversed-table PCHIP',
            'knots':len(h),'adaptation_rounds':refinement,'tested_inverse_max_B_error_T':float(abs(pred-bt).max()),
            'tested_inverse_derivative_max_relative_error':float(abs(der/exact-1).max()),'table_max_B_T':1.91,
            'inverse_domain_max_H_A_m':float(h[-1]),'inverse_domain_max_B_T':4.,'beyond_inverse_table':'Vacuum differential slope at B>=4 T where original exponential is below 1e-18',
            'original_law':self.law.metadata}
    def cf(self,h):
        return ng.IfPos(h-self.h[-1],4.+MU0*(h-self.h[-1]),self.native(h))
    def evaluate(self,h,derivative=0):
        h=np.asarray(h);return np.where(h>self.h[-1],4+MU0*(h-self.h[-1]) if derivative==0 else MU0,self.curve(h,derivative))
    def validate_native(self):
        hs=np.r_[0,np.geomspace(1e-8,self.h[-1],3000)]
        errs=[];derrs=[]
        param=ng.Parameter(1.);cf=self.cf(param);d=cf.Diff(param)
        # A point argument for coefficient evaluation is supplied by a tiny test mesh.
        from netgen.csg import unit_cube
        mesh=ng.Mesh(unit_cube.GenerateMesh(maxh=1));point=mesh(.2,.2,.2)
        for x in hs[::10]:
            param.Set(float(x));errs.append(abs(cf(point)-self.evaluate(x)));derrs.append(abs(d(point)/self.evaluate(x,1)-1))
        self.metadata['native_vs_Hermite_value_max_T']=float(max(errs));self.metadata['native_AD_vs_Hermite_derivative_max_relative']=float(max(derrs))
        assert max(errs)<1e-10 and max(derrs)<1e-8
        return self.metadata
if __name__=='__main__':
    inv=InverseSteel();m=inv.validate_native()
    (ROOT/'validation/material_inverse.json').write_text(json.dumps(m,indent=2)+'\n')
    np.savez(ROOT/'validation/inverse_table.npz',H=inv.h,B=inv.b,dBdH=inv.sl)
    print(json.dumps({k:v for k,v in m.items() if k!='original_law'},indent=2))

