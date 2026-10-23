"""Run-time helpers. This module has NOT been imported during preparation."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','NGS_NUM_THREADS'):os.environ[key]='1'
os.environ['MKL_THREADING_LAYER']='SEQUENTIAL'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
import json,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'reference/code'))
import numpy as np
import ngsolve as ng
import psutil
from scipy.optimize import brentq
from material_law import SteelLaw,MU0
from roi_evaluation import quadrature
from objective import value_and_derivative
ng.SetNumThreads(1);psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
def json_default(x):
    if isinstance(x,np.ndarray):return x.tolist()
    if isinstance(x,np.generic):return x.item()
    if isinstance(x,pathlib.Path):return str(x)
    raise TypeError(type(x).__name__)
def save(path,data):path.write_text(json.dumps(data,indent=2,default=json_default),encoding='utf-8')
def existing_law(case):
    steel=case['steel'];return SteelLaw(steel['id'],steel['tail'],steel['tail_transition_T'])
def inverse_law(law):
    def BofH(h):
        h=np.asarray(h,float)
        if np.any(h<0) or not np.isfinite(h).all():raise ValueError('Expected finite nonnegative |H|')
        return np.array([0. if x==0 else brentq(lambda b:float(law.evaluate(b))-x,0,law.bh[-1,0]+MU0*x+1,xtol=1e-13,rtol=1e-13) for x in h.ravel()]).reshape(h.shape)
    def MofH(h):return BofH(h)/MU0-np.asarray(h)
    def chi(h):
        h=np.asarray(h,float);out=np.full_like(h,1/(MU0*float(law.evaluate(0.,1)))-1);active=h>1e-8;out[active]=MofH(h[active])/h[active];return out
    return MofH,chi
def roi_points(case):
    q=case['quadrature'];x,z,w=quadrature(case['ROI'],nradius=q['nradius'],nangle=q['nangle'])
    return np.c_[x.ravel()*.001,z.ravel()*.001],w,(x,z)
def metrics(Bflat,w,center):
    _,d=value_and_derivative(Bflat.reshape(w.shape+(2,)),w)
    d.update(center_Bx_Bz_T=np.asarray(center),center_Bmag_T=float(np.linalg.norm(center)),points=int(w.size))
    return d
def Bcf(u):
    d=ng.grad(u);return ng.CF((-d[1],d[0]))
def polygon_edges(case):
    for solid in case['solids']:
        if 'M_fixed_A_m' not in solid:continue
        vertices=np.asarray(solid['vertices_m']);M=np.array(solid['M_fixed_A_m'])
        for a,b in zip(vertices,np.roll(vertices,-1,axis=0)):
            length=float(np.linalg.norm(b-a));t=(b-a)/length;n=np.array([t[1],-t[0]])
            yield a,length,t,n,float(M@n)
def pm_field_numpy(case,P):
    """Exact straight-edge integral of uniform 2D magnetic surface charge, outside PMs.

    For d=p-a, s=d.t, q=d.n, edge length L, integral =
    t/2*log((s*s+q*q)/((s-L)^2+q*q)) + n*atan2(q*L,q*q+s*(s-L)).
    No evaluation exactly on charged edges or their endpoints is permitted.
    """
    P=np.asarray(P,float).reshape(-1,2);H=np.zeros_like(P)
    for a,L,t,n,charge in polygon_edges(case):
        if charge==0:continue
        d=P-a;s=d@t;q=d@n
        if np.any((np.abs(q)<1e-14)&(s>=-1e-14)&(s<=L+1e-14)):raise ValueError('Source field requested on magnet edge')
        tang=.5*np.log((s*s+q*q)/((s-L)**2+q*q));normal=np.arctan2(q*L,q*q+s*(s-L))
        H+=charge/(2*np.pi)*(tang[:,None]*t+normal[:,None]*n)
    return H
def pm_field_cf(case):
    if not hasattr(ng,'atan2'):raise RuntimeError('NGSolve atan2 CF API not exposed; source kernel must be adapted and checked before solving.')
    Hx=ng.CF(0.);Hz=ng.CF(0.)
    for a,L,t,n,charge in polygon_edges(case):
        if charge==0:continue
        dx,dz=ng.x-float(a[0]),ng.y-float(a[1]);s=dx*float(t[0])+dz*float(t[1]);q=dx*float(n[0])+dz*float(n[1])
        tang=.5*ng.log((s*s+q*q)/((s-L)**2+q*q));normal=ng.atan2(q*L,q*q+s*(s-L))
        Hx+=charge/(2*np.pi)*(tang*float(t[0])+normal*float(n[0]));Hz+=charge/(2*np.pi)*(tang*float(t[1])+normal*float(n[1]))
    return ng.CF((Hx,Hz))
def source_preflight(case,iron,Hcf):
    # Performed only AFTER release. Independent high-order quadrature and CF checks.
    P=np.array([[-.025,-.0025],[0,-.0025],[.025,-.0025],[0,.018],[-.005,.018],[.005,.018]])
    x,w=np.polynomial.legendre.leggauss(128);H=np.zeros_like(P)
    for a,L,t,n,charge in polygon_edges(case):
        src=a+(x[:,None]+1)*.5*L*t;d=P[:,None,:]-src[None,:,:]
        H+=charge/(2*np.pi)*np.sum(d/(d*d).sum(axis=2)[:,:,None]*(w*.5*L)[None,:,None],axis=1)
    exact=pm_field_numpy(case,P);cf=np.asarray(Hcf(iron(P[:3,0],P[:3,1]))).reshape(-1,2)
    quadrature_error=float(np.max(np.abs(H-exact)));cf_error=float(np.max(np.abs(cf-exact[:3])))
    if not np.allclose(H,exact,rtol=1e-9,atol=1e-7):raise RuntimeError('PM exact edge / independent quadrature preflight failed')
    if not np.allclose(cf,exact[:3],rtol=1e-10,atol=1e-7):raise RuntimeError('PM CF / NumPy preflight failed')
    return {'points_m':P,'exact_H_A_m':exact,'quadrature_H_A_m':H,'max_abs_quadrature_error_A_m':quadrature_error,'max_abs_CF_error_A_m':cf_error}

