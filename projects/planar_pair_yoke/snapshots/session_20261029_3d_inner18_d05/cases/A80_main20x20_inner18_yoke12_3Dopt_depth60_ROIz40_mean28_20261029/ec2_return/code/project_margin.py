"""Geometry-only small-angle projection; mean prediction is verified by fresh FEM."""
import json, sys
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from design3d import constraints, constraint_jac, LO, HI, valid
R=Path(__file__).resolve().parents[1]
d=json.loads((R/'validation/margin_repair_input.json').read_text())
t=json.loads((R/'config/geometry_template.json').read_text())
x=np.asarray(d['raw']['angles10_rad']); gm=np.asarray(d['gradient']['gradient_mean_T_per_rad'])
target=.02812; step=np.pi/180
def fun(q): return .5*np.dot(q,q)
def jac(q): return q
def con(q): return np.r_[constraints(t,x+step*q)-1e-5, (d['raw']['mean_mT']/1000+gm@(step*q)-target)*1000]
def cjac(q): return np.vstack([constraint_jac(t,x+step*q)*step, gm*step*1000])
bounds=[(-2.,2.)]*9+[((LO-x[-1])/step,(HI-x[-1])/step)]
o=minimize(fun,np.zeros(10),jac=jac,method='SLSQP',bounds=bounds,constraints=[dict(type='ineq',fun=con,jac=cjac)],options=dict(ftol=1e-12,maxiter=200))
y=x+step*o.x
assert o.success and valid(t,y) and con(o.x).min()>-1e-7, str(o.message)
r=dict(method='minimum Euclidean angular displacement with linear mean prediction and exact polygon constraints; no FEM interpolation',success=bool(o.success),target_mean_mT=1000*target,predicted_mean_mT=d['raw']['mean_mT']+1000*gm@(y-x),angles10_rad=y.tolist(),angles10_deg=np.rad2deg(y).tolist(),angle_change_deg=o.x.tolist(),maximum_change_deg=float(abs(o.x).max()),minimum_gap_mm=float(constraints(t,y).min()+.5),raw_source=d['raw']['source_folder'])
(R/'validation/small_margin_geometry.json').write_text(json.dumps(r,indent=2))
print(json.dumps(r,indent=2))
