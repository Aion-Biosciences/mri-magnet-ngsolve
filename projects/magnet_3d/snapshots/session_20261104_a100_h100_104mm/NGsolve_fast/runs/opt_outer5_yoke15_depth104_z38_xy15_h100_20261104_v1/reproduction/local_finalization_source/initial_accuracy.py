"""Independent stock-assembly cold replay on the fresh ROI38 mesh."""
import json,sys,time,hashlib
from pathlib import Path
import numpy as np
import ngsolve as ng
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1';sys.path.insert(0,str(R/'code'))
from accelerated_solver import solve,Events
from forward3d import field,dump,utc
from material_inverse import InverseSteel
read=lambda p:json.loads(p.read_text());ng.SetNumThreads(8);start=time.monotonic()
state=R/'baseline/results/field';cfg=read(R/'baseline/config/case3d.json');fast=read(state/'result.json')
assert fast['complete'] and fast['nonlinear_relative_residual']<1e-12
assert fast['device']['precision']=='float64'
setup=fast['setup'];assert setup['backend']=='gpu-assembly'
coarse=setup['gpu_coarse'];assert coarse['precision']=='float64' and not coarse['factor_downcast'] and not coarse['fp64_emulation']
resident=setup['assembly']['resident_matrix'];assert resident['precision']=='float64' and resident['csr_values_reupload_bytes']==0
assert setup['cache']['graph_reuses']>0 and setup['cache']['refactors']>0
ev=Events(R/'results/initial_stock_cold')
try:
 with ng.TaskManager():
  mesh=ng.Mesh(str(state/'mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer')
  phi,result=solve(mesh,fes,cfg,backend='gpu',setup_backend='stock',events=ev,reuse_residual=False)
  ref=ng.GridFunction(fes);ref.Load(str(state/'potential.sol'));free=np.asarray(fes.FreeDofs(),bool)
  error=float(np.linalg.norm((phi.vec.FV().NumPy()-ref.vec.FV().NumPy())[free])/np.linalg.norm(ref.vec.FV().NumPy()[free]))
  samples=dict(np.load(state/'ROI.npz'));mp=mesh(*(samples['points_mm']*.001).T)
  for key in ('x','y','z','nr','VorB','facetnr','eb'):mp[key]=samples['mapped_'+key]
  B=np.asarray(field(mesh,phi,cfg,InverseSteel())(mp)).reshape(-1,3)
  field_error=float(np.max(abs(B-samples['B_T'])))
  assert error<1e-9 and field_error<1e-10 and result['nonlinear_relative_residual']<1e-12
  report=dict(passed=True,utc=utc(),wall_s=time.monotonic()-start,potential_relative_error=error,ROI_component_max_error_T=field_error,
   independent_nonlinear_residual=result['nonlinear_relative_residual'],fast_nonlinear_residual=fast['nonlinear_relative_residual'],
   cold_start=True,independent_stock_CPU_assembly_GPU_solve=True,not_all_CPU_timing=True,
   fast_solver_wall_s=fast['solver_wall_s'],stock_solver_wall_s=result['solver_wall_s'],
   GPU_FP64=True,CPU_fallback=False,resident_CSR_reupload_bytes=0,BDDC_graph_reuses=setup['cache']['graph_reuses'],BDDC_refactors=setup['cache']['refactors'],
   stable_local_BDDC_source_sha256=hashlib.sha256((R/'code/cache_bddc.cpp').read_bytes()).hexdigest(),
   numerical_thresholds_unchanged=dict(nonlinear=1e-12,coarse_symmetry=1e-12,cold_potential_relative=1e-9,cold_ROI_absolute_T=1e-10))
  dump(R/'validation/gpu_preflight.json',report);print(json.dumps(report),flush=True)
finally:ev.close()
