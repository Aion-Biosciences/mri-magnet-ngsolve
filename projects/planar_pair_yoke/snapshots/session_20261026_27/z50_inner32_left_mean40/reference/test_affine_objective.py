import sys,json,datetime
from pathlib import Path
import numpy as np
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'code'))
from objective import value_and_derivative
cz=json.loads((R/'config/case.json').read_text())['ROI']['center_mm'][1]
rng=np.random.default_rng(2601032);xy=rng.uniform([-5,cz-1],[5,cz+1],(500,2));w=rng.uniform(.1,1,500);w/=w.sum()
B=rng.normal(0,.001,(500,2))+[.04,.01];d=rng.normal(0,.003,(500,2));checks=[]
for lam in [0.,.1,1.]:
 kw=dict(coordinates_mm=xy,center_mm=[0,cz],slope_weight=lam)
 j,m,dj=value_and_derivative(B,w,d,**kw);h=1e-4
 jp,mp=value_and_derivative(B+h*d,w,**kw);jm,mm=value_and_derivative(B-h*d,w,**kw)
 rel=abs((jp-jm)/(2*h)-dj)/max(abs(dj),1e-20)
 dm=float(np.sum(w*np.sum(B*d,axis=1)/np.linalg.norm(B,axis=1)))
 meanerr=abs((mp['mean_B_T']-mm['mean_B_T'])/(2*h)-dm)
 assert rel<1e-7 and meanerr<1e-11 and abs(m['projection_variance_identity_error_T2'])<1e-18
 if lam==1:assert abs(j-m['relative_variance'])<1e-15
 checks.append(dict(lambda_=lam,objective_FD_relative_error=rel,mean_FD_absolute_error_T=meanerr))
b=.06+xy[:,0]*.001*.2+(xy[:,1]-cz)*.001*(-.3)
j,m=value_and_derivative(np.stack((b,np.zeros_like(b)),axis=1),w,coordinates_mm=xy,center_mm=[0,cz],slope_weight=.1)
assert m['residual_RMS_ppm']<1e-8 and np.allclose([m['gx_T_per_m'],m['gz_T_per_m']],[.2,-.3],atol=1e-12)
constant=np.tile([.04,.03],(500,1));j,m=value_and_derivative(constant,w,coordinates_mm=xy,center_mm=[0,cz],slope_weight=.1);assert j<1e-29
try:value_and_derivative(np.zeros_like(B),w,coordinates_mm=xy,center_mm=[0,cz],slope_weight=.1)
except FloatingPointError:pass
else:raise AssertionError('Zero field not rejected')
data=dict(passed=True,checks=checks,affine_field_exact=True,lambda1_old_CV_squared_identity=True,constant_field=True,zero_field_rejected=True,UTC=datetime.datetime.now(datetime.timezone.utc).isoformat())
(R/'reference/objective_unit_tests_retest.json').write_text(json.dumps(data,indent=2)+'\n');print(json.dumps(data))
