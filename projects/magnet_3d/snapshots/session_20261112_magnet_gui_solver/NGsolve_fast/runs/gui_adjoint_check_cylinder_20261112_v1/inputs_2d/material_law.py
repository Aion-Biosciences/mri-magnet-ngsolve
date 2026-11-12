"""Explicit provisional 45# steel laws; never substitutes the legacy material.

H(B) is monotone PCHIP through the published points, without smoothing.
Beyond the last point a C1 tail approaches vacuum differential reluctivity.
The 0.05 T transition scale is an assumption, assessed separately if used.
"""
import numpy as np
from scipy.interpolate import PchipInterpolator,CubicSpline
import ngsolve as ng

MU0=4*np.pi*1e-7
TABLES={
 'sensors2024':{'url':'https://www.mdpi.com/1424-8220/24/11/3689','table':'Table 2','grade':'No. 45 steel','H':[0,245.8,414.6,550.5,673.6,818.6,996.4,1239.6,1723.8,2375,3078.8,4245.2,6495.1,9429.7,11910.6,16018.6,19201.7],'B':[0,.089,.185,.287,.402,.571,.748,.897,1.091,1.259,1.378,1.497,1.632,1.747,1.813,1.866,1.87]},
 'ma2015':{'url':'https://www.extrica.com/article/16015/pdf','table':'Table 3, printed page 3602; table 2 is NOT 45#','grade':'45# steel','H':[0,500,1000,2500,5000,7500,10000,15000],'B':[0,.8,1.16,1.67,1.73,1.75,1.81,1.91]}}

class SteelLaw:
    def __init__(self,name,tail='vacuum_c1',transition_T=.05):
        if tail not in ('vacuum_c1','endpoint_linear'):raise ValueError('Unknown high-field tail')
        if not np.isfinite(transition_T) or transition_T<=0:raise ValueError('Tail transition must be positive')
        source=TABLES[name];self.name=name;self.tail=tail;self.transition_T=transition_T
        self.bh=np.c_[source['B'],source['H']];self.curve=PchipInterpolator(self.bh[:,0],self.bh[:,1]);self.end_slope=float(self.curve(self.bh[-1,0],1))
        assert np.all(np.diff(self.bh,axis=0)>0)
        natural=CubicSpline(self.bh[:,0],self.bh[:,1],bc_type='natural')
        xx=np.linspace(0,self.bh[-1,0],100001)
        self.metadata={'id':name,**source,'heat_treatment':'Not specified in the retrieved source. Not matched to the purchased lot.','provenance_class':'Published analysis input, NOT verified lot measurement or uncertainty bound. No assumed equivalence to S45C/AISI1045.','interpolation':'Monotone PCHIP H(B), exact tabulated points; consistent derivative via NGSolve AD','tail':tail,'tail_transition_T':transition_T,'tail_formula':'Hend+s_end*x+(1/mu0-s_end)*(x-delta*(1-exp(-x/delta))), x=B-Bend>=0' if tail=='vacuum_c1' else 'Hend+s_end*(B-Bend)','endpoint_slope_A_m_T':self.end_slope,'last_secant_A_m_T':float(np.diff(self.bh[-2:,1])[0]/np.diff(self.bh[-2:,0])[0]),'natural_cubic_min_dH_dB':float(natural(xx,1).min()),'pchip_min_dH_dB':float(self.curve(xx,1).min()),'source_points_modified':False}
        assert self.metadata['pchip_min_dH_dB']>0
        # Exact cubic Bezier representation of the SAME PCHIP pieces. Triple
        # internal knots avoid evaluating every IfPos branch in each quadrature.
        b,H=self.bh.T;slopes=self.curve(b,1);knots=[float(b[0])]*4;coeff=[]
        for i,width in enumerate(np.diff(b)):
            coeff.extend([float(H[i]),float(H[i]+width*slopes[i]/3),float(H[i+1]-width*slopes[i+1]/3)])
            if i<len(b)-2:knots.extend([float(b[i+1])]*3)
        coeff.append(float(H[-1]));knots.extend([float(b[-1])]*4)
        self.native=ng.BSpline(4,knots,coeff)
        self.metadata['NGSolve_representation']='Algebraically equivalent piecewise cubic Bezier/B-spline; PCHIP values and first derivatives tested against SciPy. No source or interpolation change.'

    def evaluate(self,b,derivative=0):
        b=np.asarray(b);x=np.maximum(b-self.bh[-1,0],0);s=self.end_slope;delta=self.transition_T
        if derivative==0:
            tail=self.bh[-1,1]+s*x
            if self.tail=='vacuum_c1':tail=tail+(1/MU0-s)*(x+delta*np.expm1(-x/delta))
        elif derivative==1:
            tail=np.full_like(x,s)
            if self.tail=='vacuum_c1':tail=tail+(1/MU0-s)*(-np.expm1(-x/delta))
        else:raise ValueError('Only values and first derivative supported')
        return np.where(b>self.bh[-1,0],tail,self.curve(b,derivative))

    def cf(self,b):
        # Clamp the tail's exponential argument also in unselected branches.
        x=ng.IfPos(b-self.bh[-1,0],b-self.bh[-1,0],0)
        tail=self.bh[-1,1]+self.end_slope*x
        if self.tail=='vacuum_c1':tail+=(1/MU0-self.end_slope)*(x-self.transition_T*(1-ng.exp(-x/self.transition_T)))
        return ng.IfPos(b-self.bh[-1,0],tail,self.native(b))

def steel_statistics(mesh,field,table_max):
    # Seven interior samples per triangular steel element. Pointwise maxima at
    # sharp corners are mesh dependent; do not present this as a certified max.
    bary=np.array([[1/3,1/3,1/3],[.8,.1,.1],[.1,.8,.1],[.1,.1,.8],[.05,.475,.475],[.475,.05,.475],[.475,.475,.05]])
    vertices=[np.array([mesh[v].point for v in el.vertices]) for el in mesh.Elements() if el.mat=='steel']
    pts=np.einsum('ij,kjl->kil',bary,np.asarray(vertices)).reshape(-1,2)
    vals=np.asarray(field(mesh(pts[:,0],pts[:,1])));mag=np.linalg.norm(vals,axis=1);idx=int(np.argmax(mag))
    return {'max_sampled_B_T':float(mag[idx]),'max_sample_position_reference_m':pts[idx].tolist(),'samples':len(mag),'sampling':'Seven interior barycentric samples per steel triangle. Corner maximum is mesh dependent; not a certified supremum.','fraction_samples_above_table_endpoint':float(np.mean(mag>table_max)),'table_endpoint_B_T':float(table_max),'percentiles_T':dict(zip(['50','95','99'],map(float,np.percentile(mag,[50,95,99]))))}
