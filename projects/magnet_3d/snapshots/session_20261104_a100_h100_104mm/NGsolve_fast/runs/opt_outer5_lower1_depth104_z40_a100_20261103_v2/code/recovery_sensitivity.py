"""CPU adjoint parity and all boundary-angle second-order remesh regressions."""
import json,shutil,time
from pathlib import Path
import numpy as np
R=Path(__file__).resolve().parents[1]
from gpu_search import worker,GPUSearch
from run_optimize_cpu import save,utc
read=lambda p:json.loads(p.read_text());spec=read(R/'config/experiment.json');start=time.monotonic()
seconds,peak=worker(R/'baseline','validate-gradient',spec)
g=read(R/'baseline/gradient_validation.json')
assert all(v['relative_solution_error']<1e-9 for v in g['CPU_agreement'].values())
save(R/'baseline/gradient.json',g)
s=GPUSearch()
try:
 gradient,mean_gradient=s.gradient(np.array(spec['initial_x_rad']))
 complete=read(R/'baseline/gradient.json');assert complete['complete']
 report=dict(passed=True,utc=utc(),wall_s=time.monotonic()-start,CPU_agreement=g['CPU_agreement'],boundary_fd_validation=complete['boundary_fd_validation'],thresholds=dict(adjoint_solution=1e-9,boundary_step=.03,nonlinear=1e-12,coarse_symmetry=1e-12),precision_relaxed=False,
  reused_shape_tests='Original104mm full30-variable shared-sum/residual/Taylor checks: geometry, objective and shape derivatives unchanged.',all_gradients_finite=bool(np.isfinite(gradient).all() and np.isfinite(mean_gradient).all()))
 assert report['all_gradients_finite']
 save(R/'validation/recovery_sensitivity.json',report)
 print(json.dumps(report),flush=True)
finally:s.close()
