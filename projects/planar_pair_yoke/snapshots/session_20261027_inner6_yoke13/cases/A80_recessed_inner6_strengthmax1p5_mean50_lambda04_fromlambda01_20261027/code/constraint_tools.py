"""Per-case hard mean-field constraint and bounded-polar KKT diagnostics."""
import numpy as np
import json
from pathlib import Path
STRENGTH_MAX=float(json.loads((Path(__file__).resolve().parents[1]/"config/optimization.json").read_text())["strength_bounds"][1])
def source(p):
 p=np.asarray(p);s=p[3:]
 if np.min(s)<0 or np.max(s)>STRENGTH_MAX:raise ValueError('Strength outside configured bounds')
 return np.r_[s*np.cos(p[:3]),s*np.sin(p[:3])]
def polar(q):return np.r_[np.arctan2(q[3:],q[:3]),np.hypot(q[:3],q[3:])]
def chain(p,g):
 t,s=p[:3],p[3:];a,b=g[:3],g[3:]
 return np.r_[s*(-np.sin(t)*a+np.cos(t)*b),np.cos(t)*a+np.sin(t)*b]
def projected(p,g):
 r=np.asarray(g).copy();rr=r[3:]
 rr[(p[3:]<=1e-10)&(rr>0)]=0;rr[(p[3:]>=STRENGTH_MAX-1e-10)&(rr<0)]=0
 return r
def diagnostics(p,g,gm,mean,objective_scale,bound):
 gf=chain(p,np.asarray(g))*objective_scale;gc=chain(p,np.asarray(gm))/bound;c=mean/bound-1
 # Equality-active KKT multiplier estimate from variables without active bounds.
 free=np.r_[np.ones(3,dtype=bool),(p[3:]>1e-10)&(p[3:]<STRENGTH_MAX-1e-10)]
 active=c<=1e-6;den=float(gc[free]@gc[free])
 lam=max(0.,float(gf[free]@gc[free])/den) if active and den>0 else 0.
 lag=gf-lam*gc;pg=projected(p,lag)
 return dict(mean_B_T=float(mean),requested_mean_floor_T=float(bound),mean_margin_T=float(mean-bound),constraint_scaled=float(c),mean_feasible=bool(mean>=bound),lambda_estimated=lam,lambda_sign_convention='L=f_scaled-lambda*(mean/lower-1),lambda>=0',constraint_active_for_KKT=bool(active),projected_Lagrangian_gradient_inf=float(np.max(abs(pg))),objective_projected_gradient_inf=float(np.max(abs(projected(p,gf)))),complementarity_abs=float(abs(lam*c)),strength_feasible=bool(np.min(p[3:])>=-1e-12 and np.max(p[3:])<=STRENGTH_MAX+1e-12),full_gradient_scaled=gf.tolist(),mean_constraint_gradient=gc.tolist(),projected_Lagrangian_gradient=pg.tolist())
