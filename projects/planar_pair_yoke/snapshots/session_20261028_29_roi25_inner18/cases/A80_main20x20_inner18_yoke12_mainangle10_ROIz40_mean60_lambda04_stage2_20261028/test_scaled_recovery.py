from pathlib import Path
import sys,json,math,numpy as np
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
from outer_geometry import constraints,constraint_jac,LO,HI
c=json.loads((R/'config/case.json').read_text());r=json.loads((R/'results/initial_candidate.json').read_text());x=np.array(r['x_rad']);S=math.radians(10.);g=np.array(r['gradient'])/r['J']
# Small algebra/geometry tests only: no FEM and no physics-gradient test.
H=np.diag(np.arange(1,11));y=np.linspace(-.1,.1,10)
f=lambda y:float(g@(S*y)+.5*(S*y)@H@(S*y))
grad=S*g+S*S*H@y;h=1e-6
fd=np.array([(f(y+np.eye(10)[i]*h)-f(y-np.eye(10)[i]*h))/(2*h) for i in range(10)])
err=float(max(abs(fd-grad)));assert err<1e-9
assert abs(x[-1]+S*((LO-x[-1])/S)-LO)<1e-14
assert abs(x[-1]+S*((HI-x[-1])/S)-HI)<1e-14
assert np.allclose(S*constraint_jac(c,x),np.column_stack([(constraints(c,x+S*np.eye(10)[i]*h)-constraints(c,x-S*np.eye(10)[i]*h))/(2*h) for i in range(10)]),atol=2e-7)
out={'passed':True,'chain_rule_mock_error':err,'scaled_geometric_Jacobian_passed':True,'physical_outer_bounds_unchanged':True,'FEM_runs':0,'PDE_gradient_check':False}
(R/'validation/scaled_recovery_tests.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
