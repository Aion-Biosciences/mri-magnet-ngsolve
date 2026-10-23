"""Smooth feasible coordinates: theta[4] rad, z[4] m, x[4] m."""
import math
import numpy as np
from case_spec import read_case

class Dual:
    def __init__(self,v,g=None):self.v=float(v);self.g=np.zeros(12) if g is None else np.asarray(g,dtype=float)
    def __add__(self,b):b=dual(b);return Dual(self.v+b.v,self.g+b.g)
    __radd__=__add__
    def __neg__(self):return Dual(-self.v,-self.g)
    def __sub__(self,b):return self+-dual(b)
    def __rsub__(self,b):return dual(b)+-self
    def __mul__(self,b):b=dual(b);return Dual(self.v*b.v,self.g*b.v+self.v*b.g)
    __rmul__=__mul__
    def __truediv__(self,b):b=dual(b);return Dual(self.v/b.v,(self.g*b.v-self.v*b.g)/(b.v*b.v))
    def __rtruediv__(self,b):return dual(b)/self
def dual(a):return a if isinstance(a,Dual) else Dual(a)
class Interval:
    def __init__(self,lo,hi=None):self.lo=float(lo);self.hi=float(lo if hi is None else hi);assert self.lo<=self.hi
    def __add__(self,b):b=interval(b);return Interval(self.lo+b.lo,self.hi+b.hi)
    __radd__=__add__
    def __neg__(self):return Interval(-self.hi,-self.lo)
    def __sub__(self,b):return self+-interval(b)
    def __rsub__(self,b):return interval(b)+-self
    def __mul__(self,b):
        b=interval(b);p=[self.lo*b.lo,self.lo*b.hi,self.hi*b.lo,self.hi*b.hi];return Interval(min(p),max(p))
    __rmul__=__mul__
    def __truediv__(self,b):
        b=interval(b);assert b.lo*b.hi>0,'Interval division through zero';return self*Interval(1/b.hi,1/b.lo)
    def __rtruediv__(self,b):return interval(b)/self
def interval(a):return a if isinstance(a,Interval) else Interval(a)
def sq(a):
    if isinstance(a,Interval):return Interval(0 if a.lo<=0<=a.hi else min(a.lo*a.lo,a.hi*a.hi),max(a.lo*a.lo,a.hi*a.hi))
    return a*a
def root(a):
    if isinstance(a,Dual):v=math.sqrt(a.v);return Dual(v,a.g/(2*v))
    if isinstance(a,Interval):return Interval(math.sqrt(max(0,a.lo)),math.sqrt(a.hi))
    return math.sqrt(a)
def sin(a):
    if isinstance(a,Dual):return Dual(math.sin(a.v),math.cos(a.v)*a.g)
    if isinstance(a,Interval):
        if a.hi-a.lo>=2*math.pi:return Interval(-1,1)
        vals=[math.sin(a.lo),math.sin(a.hi)]
        for k in range(math.ceil((a.lo-math.pi/2)/math.pi),math.floor((a.hi-math.pi/2)/math.pi)+1):vals.append((-1.)**k)
        return Interval(min(vals),max(vals))
    return math.sin(a)
def cos(a):return sin(a+math.pi/2)
def smooth_abs(a,delta):return root(sq(a)+delta*delta)
def _smooth_value(a,b,eta,kind):
    d=a-b;r=math.hypot(d,eta);correction=eta*eta/(2*(r+abs(d)))
    return max(a,b)+correction if kind=='max_upper' else min(a,b)-correction+(eta/2 if kind=='min_upper' else 0)
def smooth_extreme(a,b,eta,kind):
    if isinstance(a,Interval) or isinstance(b,Interval):
        a,b=interval(a),interval(b);return Interval(_smooth_value(a.lo,b.lo,eta,kind),_smooth_value(a.hi,b.hi,eta,kind))
    if isinstance(a,Dual) or isinstance(b,Dual):
        a,b=dual(a),dual(b);d=a.v-b.v;r=math.hypot(d,eta);w=.5*(1+d/r) if kind=='max_upper' else .5*(1-d/r)
        return Dual(_smooth_value(a.v,b.v,eta,kind),w*a.g+(1-w)*b.g)
    return _smooth_value(a,b,eta,kind)
def smax(a,b,e):return smooth_extreme(a,b,e,'max_upper')
def smin_lo(a,b,e):return smooth_extreme(a,b,e,'min_lower')
def smin_hi(a,b,e):return smooth_extreme(a,b,e,'min_upper')
def support_min_upper(values,tau):
    """Permutation-invariant smooth upper approximation of min, <=tau*log(N) excess."""
    def numeric(v):
        v=np.asarray(v,dtype=float);m=float(v.min());w=np.exp(-(v-m)/tau);total=float(w.sum())
        return m+tau*(math.log(len(v))-math.log(total)),w/total
    if any(isinstance(q,Interval) for q in values):
        q=[interval(a) for a in values];return Interval(numeric([a.lo for a in q])[0],numeric([a.hi for a in q])[0])
    if any(isinstance(q,Dual) for q in values):
        q=[dual(a) for a in values];v,w=numeric([a.v for a in q]);return Dual(v,sum(b*a.g for a,b in zip(q,w)))
    return numeric(values)[0]
def lerp(a,b,u):
    if any(isinstance(q,Interval) for q in (a,b,u)):
        a,b,u=interval(a),interval(b),interval(u)
        assert b.lo>=a.hi and 0<=u.lo<=u.hi<=1
        return Interval(a.lo+(b.lo-a.lo)*u.lo,a.hi+(b.hi-a.hi)*u.hi)
    return a+(b-a)*u
def half_extent(t,size,cfg):
    delta=cfg['design']['smooth_abs_delta'];return size/2*(smooth_abs(cos(t),delta)+smooth_abs(sin(t),delta))
def separation_x(ta,tb,za,zb,sa,sb,cfg):
    """Sufficient dx for separation by epsilon using genuine support normals.
    Smoothed minimum is ABOVE the smallest sufficient separation. Normals
    approach square edge normals; no all-angle circle envelope is imposed."""
    d=cfg['design'];eps=d['clearance_mm'];delta=d['smooth_support_delta'];dn=d['smooth_normal_delta'];eta=d['smooth_min_eta_mm']
    slopes=[0.]
    for t in (ta,tb):
        for nx,nz in ((cos(t),sin(t)),(-sin(t),cos(t))):slopes.append(nx*nz/(sq(nx)+dn*dn))
    candidates=[]
    for k in slopes:
        h=0.
        for t,s in ((ta,sa),(tb,sb)):h+=s/2*(smooth_abs(cos(t)+k*sin(t),delta)+smooth_abs(-sin(t)+k*cos(t),delta))
        candidates.append(h+eps*root(1+sq(k))-k*(zb-za))
    return support_min_upper(candidates,eta)
def _construct(y,cfg):
    d=cfg['design'];g=cfg['geometry_mm'];eta=d['smooth_max_eta_mm'];gap=d['clearance_mm'];sizes=g['inner_sizes_mm'];scale=d['angle_scale_rad']
    t=[q*scale for q in y[:4]];h=[half_extent(a,s,cfg) for a,s in zip(t,sizes)];ell=[smax(3.,a+gap,eta) for a in h]
    z=[lerp(a,7,u) for a,u in zip(ell,y[4:8])]
    eta=d['horizontal_smooth_eta_mm']
    bounds=g['horizontal_bounds_mm'];xl=[b[0] for b in bounds];xu=[b[1] for b in bounds]
    # Extreme-x vertices have |vertical offset|<=side/2, hence lie within
    # main-magnet z=0..10 for all permitted center heights.
    xl[0]=smax(xl[0],-20+h[0]+gap,eta);xu[3]=smin_lo(xu[3],20-h[3]-gap,eta)
    x=[None]*4;x[0]=lerp(xl[0],xu[0],y[8]);x[3]=lerp(xl[3],xu[3],y[11])
    dl=separation_x(t[0],t[1],z[0],z[1],sizes[0],sizes[1],cfg)
    dr=separation_x(t[2],t[3],z[2],z[3],sizes[2],sizes[3],cfg)
    xl[1]=smax(xl[1],x[0]+dl,eta);xu[2]=smin_lo(xu[2],x[3]-dr,eta)
    x[1]=lerp(xl[1],xu[1],y[9]);x[2]=lerp(xl[2],xu[2],y[10])
    return t+[q*.001 for q in z]+[q*.001 for q in x],dict(lower_height=ell,x_lower=xl,x_upper=xu,pair_required_dx=[dl,dr])
def to_physical_jacobian(y):
    y=np.asarray(y,dtype=float)
    if y.shape!=(12,) or not np.all(np.isfinite(y)):raise ValueError('Twelve finite variables required')
    if np.min(y[4:]) < -1e-12 or np.max(y[4:])>1+1e-12:raise ValueError('Position coordinates outside [0,1]')
    v,_=_construct([Dual(a,np.eye(12)[i]) for i,a in enumerate(y)],read_case())
    return np.array([q.v for q in v]),np.array([q.g for q in v])
def to_physical(y):return to_physical_jacobian(y)[0]
def chain_gradient(y,g):return to_physical_jacobian(y)[1].T@np.asarray(g)
def from_physical(p):
    p=np.asarray(p,dtype=float);cfg=read_case();d=cfg['design'];g=cfg['geometry_mm'];t=p[:4];z=p[4:8]*1000;x=p[8:]*1000
    h=[half_extent(a,s,cfg) for a,s in zip(t,g['inner_sizes_mm'])];ell=np.array([smax(3,a+d['clearance_mm'],d['smooth_max_eta_mm']) for a in h]);u=(z-ell)/(7-ell)
    y=np.r_[t/d['angle_scale_rad'],u,np.zeros(4)]
    _,b=_construct(y,cfg);y[8]=(x[0]-b['x_lower'][0])/(b['x_upper'][0]-b['x_lower'][0]);y[11]=(x[3]-b['x_lower'][3])/(b['x_upper'][3]-b['x_lower'][3])
    _,b=_construct(y,cfg)
    for j in (1,2):y[8+j]=(x[j]-b['x_lower'][j])/(b['x_upper'][j]-b['x_lower'][j])
    if min(y[4:])<-1e-10 or max(y[4:])>1+1e-10:raise ValueError('Physical candidate outside smooth feasible representation')
    y[4:]=np.clip(y[4:],0,1)
    assert np.max(abs(to_physical(y)-p))<1e-12
    return y
def physical_initial():
    c=read_case();g=c['geometry_mm'];return np.r_[np.deg2rad(c['angles']['initial_deg_left_to_right']),np.array(g['initial_centers_z_mm'])*.001,np.array(g['initial_centers_x_mm'])*.001]
def physical_enclosure(bounds):return _construct([Interval(*b) for b in bounds],read_case())[0]
def certified_local_box(ev,y):
    """Interval enclosure plus Frobenius bound for EVERY candidate in a box."""
    c=read_case();scale=c['design']['angle_scale_rad'];alpha=np.full(4,np.deg2rad(4.)/scale);radius=np.full(8,.25/4)
    for attempt in range(100):
        lo=np.maximum(0,y[4:]-radius);hi=np.minimum(1,y[4:]+radius);bounds=list(zip(y[:4]-alpha,y[:4]+alpha))+list(zip(lo,hi));enclosure=physical_enclosure(bounds)
        dz=np.array([max(abs(q.lo-ev.base[4+i]),abs(q.hi-ev.base[4+i])) for i,q in enumerate(enclosure[4:8])]);dx=np.array([max(abs(q.lo-ev.base[8+i]),abs(q.hi-ev.base[8+i])) for i,q in enumerate(enclosure[8:])]);a=alpha*scale
        ga,gc,gz,gx=ev.map_norms;bound=float(np.max(np.sum((1-np.cos(a))[:,None]*ga+np.sin(a)[:,None]*gc+dz[:,None]*gz+dx[:,None]*gx,axis=0)))+1e-12
        if bound<=.4:break
        alpha*=.8;radius*=.8
    else:raise RuntimeError('Unable to certify local map')
    return [(float(a),float(b)) for a,b in bounds],dict(F_minus_I_norm_upper_bound=bound,guaranteed_min_det=(1-bound)**2,guaranteed_max_relative_condition=(1+bound)/(1-bound),max_angle_step_deg=np.rad2deg(a).tolist(),physical_height_change_upper_mm=(dz*1000).tolist(),physical_x_change_upper_mm=(dx*1000).tolist(),interval_enclosure_physical=[[q.lo,q.hi] for q in enclosure],only_local_mesh_box=True,interval_roundoff_margin_added=1e-12)
