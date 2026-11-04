"""Cold stable-solver replay at previously independently validated trial33."""
import json,sys,time,shutil
from pathlib import Path
import numpy as np,ngsolve as ng
R=Path(__file__).resolve().parents[1];O=R.with_name('opt_outer5_lower1_depth104_z40_a100_20261103_v1')
from gpu_search import prepare_field
from accelerated_solver import solve,Events
from forward3d import dump,field
from material_inverse import InverseSteel
read=lambda p:json.loads(p.read_text())
spec=read(R/'config/experiment.json');template=read(R/'config/geometry_template.json');old=read(R/'source/resume_selected.json')
dest=R/'baseline'
if not dest.exists():prepare_field(dest,spec['initial_x_rad'],spec,template)
else:
 assert not (dest/'fit_result.json').exists() and not (dest/'results/field').exists()
 assert read(dest/'request.json')['x_rad']==spec['initial_x_rad']
cfg=read(dest/'config/case3d.json');source=Path(old['source_folder'])/'results/field';ev=Events(R/'results/recovery_cold');ng.SetNumThreads(8);t=time.monotonic()
try:
 with ng.TaskManager():
  mesh=ng.Mesh(str(source/'mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer')
  shutil.copy2(source/'mesh.vol',ev.folder/'mesh.vol');shutil.copy2(source/'geometry.json',ev.folder/'geometry.json')
  phi,result=solve(mesh,fes,cfg,backend='gpu',setup_backend='gpu-assembly',events=ev,reuse_residual=True)
  ref=ng.GridFunction(fes);ref.Load(str(source/'potential.sol'));free=np.asarray(fes.FreeDofs(),bool)
  error=float(np.linalg.norm((phi.vec.FV().NumPy()-ref.vec.FV().NumPy())[free])/np.linalg.norm(ref.vec.FV().NumPy()[free]))
  z=dict(np.load(source/'ROI.npz'));m=result['metrics']
  zz=dict(np.load(ev.folder/'ROI.npz'));b_error=float(np.max(abs(zz['B_T']-z['B_T'])))
  assert error<1e-9 and b_error<1e-10 and result['nonlinear_relative_residual']<1e-12
  row=dict(old);row.update(m,source_folder=str(dest),nonlinear_residual=result['nonlinear_relative_residual'],setup=result['setup'],timing_s=result['timing_s'],wall_s=time.monotonic()-t,retained_for_on_demand_gradient=False)
  dump(dest/'fit_result.json',row);shutil.copy2(source/'axis.csv',dest/'axis.csv');shutil.copy2(source/'axis.csv',ev.folder/'axis.csv')
  shutil.copytree(ev.folder,dest/'results/field')
  spec.update(initial_J=row['J'],initial_mean_mT=row['mean_mT']);dump(R/'config/experiment.json',spec)
  report=dict(passed=True,wall_s=time.monotonic()-t,potential_relative_error=error,ROI_component_max_error_T=b_error,nonlinear_residual=row['nonlinear_residual'],metrics=m,source_independent_validation=str(O/'independent_checks'),cold_start=True,threshold_relaxed=False)
  dump(R/'validation/recovery_cold.json',report);print(json.dumps(report),flush=True)
finally:ev.close()
