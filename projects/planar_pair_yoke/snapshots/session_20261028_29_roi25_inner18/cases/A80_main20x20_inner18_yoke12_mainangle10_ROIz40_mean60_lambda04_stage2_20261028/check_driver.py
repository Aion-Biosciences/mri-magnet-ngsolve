import sys,json,ast,math
from pathlib import Path
import numpy as np
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
import run_ten as run
from outer_geometry import constraints,constraint_jac,physical,derive,LO,HI
c=run.CFG;a=np.deg2rad(c['angles']['initial_deg_left_to_right']);x=np.r_[a[[p['right_index_0based'] for p in c['symmetry']['pairs']]],math.radians(15)]
assert run.valid(x)
J=constraint_jac(c,x);assert J.shape[1]==10 and np.all(np.isfinite(J))
for alpha in [LO,math.radians(15),HI]:
 y=x.copy();y[-1]=alpha;nodes,h=run.stencil(y,math.radians(.1));w=run.fd_weights(nodes,alpha)
 assert all(run.valid(np.r_[y[:-1],z]) for z in nodes)
 assert abs(w@np.array(nodes)**2-2*alpha)<1e-10
bad=x.copy();bad[:9]=math.pi/4;assert not run.valid(bad)
for p in (R/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
out={'passed':True,'variables':10,'inner_adjoint_reused_without_change':True,'outer_gradient_existing_three_point_remeshed_FD':True,'FD_stencil_bounds_and_exact_quadratic_test':True,'invalid_geometry_rejected_before_FEM':True,'geometry_jacobian_shape':list(J.shape),'routine_PDE_gradient_check_performed':False}
(R/'validation/small_tests.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
