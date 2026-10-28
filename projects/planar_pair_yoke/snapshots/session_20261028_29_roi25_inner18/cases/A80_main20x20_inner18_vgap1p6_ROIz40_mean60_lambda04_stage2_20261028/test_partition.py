from pathlib import Path
import sys,json,time
import numpy as np
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
import ngsolve as ng
from shape_adjoint import ShapeEvaluator
from case_spec import read_case,physical
ng.SetNumThreads(8)
with ng.TaskManager():
 e=ShapeEvaluator(R/'evaluations/initial/mesh.vol',R/'evaluations/initial/solution.sol',epoch='partition_test')
 old=ng.BilinearForm(e.fes,symmetric=True);old+=e.unpartitioned_integrand.Compile()*ng.dx(bonus_intorder=6)
 c=read_case();x=np.deg2rad([c['angles']['initial_deg_left_to_right'][p['right_index_0based']] for p in c['symmetry']['pairs']]);records=[]
 for step in [0.,.1]:
  xx=x.copy();xx[0]+=np.deg2rad(step);e.set_theta(physical(xx,c));a=e.u.vec.CreateVector();b=e.u.vec.CreateVector()
  t=time.perf_counter();old.Apply(e.u.vec,a);old_s=time.perf_counter()-t;t=time.perf_counter();e.form.Apply(e.u.vec,b);new_s=time.perf_counter()-t
  error=float(np.linalg.norm((a.FV().NumPy()-b.FV().NumPy())[e.free])/e.res_scale)
  assert error<1e-12,error
  records.append(dict(pair1_delta_deg=step,normalized_residual_vector_difference=error,old_apply_s=old_s,partition_apply_s=new_s))
 e.set_theta(e.base);t=time.perf_counter();old.AssembleLinearization(e.u.vec);old_s=time.perf_counter()-t;t=time.perf_counter();e.form.AssembleLinearization(e.u.vec);new_s=time.perf_counter()-t
 v=e.u.vec.CreateVector();v.FV().NumPy()[:]=np.random.default_rng(17).standard_normal(e.fes.ndof);v.FV().NumPy()[~e.free]=0
 a=e.u.vec.CreateVector();b=e.u.vec.CreateVector();a.data=old.mat*v;b.data=e.form.mat*v
 err=float(np.linalg.norm((a.FV().NumPy()-b.FV().NumPy())[e.free])/np.linalg.norm(a.FV().NumPy()[e.free]));assert err<1e-12
 out=dict(passed=True,residual_checks=records,Jacobian_action_relative_difference=err,old_assembly_s=old_s,partition_assembly_s=new_s,quadrature_and_materials_unchanged=True)
 (R/'results/partition_consistency.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
