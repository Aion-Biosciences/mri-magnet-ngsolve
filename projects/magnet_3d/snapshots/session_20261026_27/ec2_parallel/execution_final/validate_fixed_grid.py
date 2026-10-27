import json,sys
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent;W=HERE.parent
code=W/'ec2_parallel_20261025/case/code'
if not code.exists():code=HERE/'case/code'
sys.path.insert(0,str(code))
from fixed_grid_recovery3d import FixedGridRecovery,fixed_grid_points
b=np.array([.003,.0007,-.0002]);J=np.array([[1e-4,2e-5,-3e-5],[-2e-5,4e-5,1e-5],[3e-5,-1e-5,6e-5]])
H=np.array([[[2e-5,1e-5,0.],[1e-5,-3e-5,2e-6],[0.,2e-6,1e-5]],
            [[1e-5,0.,3e-6],[0.,2e-5,0.],[3e-6,0.,-1e-5]],
            [[-2e-5,4e-6,0.],[4e-6,1e-5,1e-6],[0.,1e-6,2e-5]]])
zs=np.linspace(89,91,81);pts=fixed_grid_points(zs);x=pts-np.array([0,0,90])
values=b+x@J.T+.5*np.einsum('ni,kij,nj->nk',x,H,x)
fit=FixedGridRecovery(values,zs);r=fit.evaluate_axis(90)
bn=np.linalg.norm(b);g=J.T@b/bn;h=(J.T@J+np.einsum('k,kij->ij',b,H))/bn-np.outer(J.T@b,J.T@b)/bn**3
ge=float(np.max(np.abs(np.array(r['gradient_uT_per_mm'])/1e6-g)))
he=float(np.max(np.abs(np.array(r['Hessian_uT_per_mm2'])/1e6-h)))
assert ge<1e-13 and he<1e-13
result={'passed':True,'known_quadratic_vector_field':True,'gradient_abs_error_T_per_mm':ge,
    'Hessian_abs_error_T_per_mm2':he,'no_FEM_case_or_optimization_executed':True}
(HERE/'fixed_grid_analytic_validation.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
