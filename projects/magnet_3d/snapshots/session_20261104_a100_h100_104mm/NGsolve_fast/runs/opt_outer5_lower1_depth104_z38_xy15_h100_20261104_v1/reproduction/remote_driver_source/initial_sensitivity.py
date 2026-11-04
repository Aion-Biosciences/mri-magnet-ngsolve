"""ROI38 observation/adjoint parity, bounded outer FD, and mixed shape Taylor."""
import gc,json,sys,time
from pathlib import Path
import numpy as np
import ngsolve as ng
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v1';sys.path.insert(0,str(R/'code'))
from gpu_search import worker,GPUSearch
from forward3d import dump,field,utc
from adjoint import Observation,GeometryMotion
from accelerated_solver import solve,Events
from material_inverse import InverseSteel
from design3d import build,valid
from roi_objective import analyze
read=lambda p:json.loads(p.read_text());spec=read(R/'config/experiment.json');start=time.monotonic();ng.SetNumThreads(8)
assert read(R/'validation/gpu_preflight.json')['passed']
worker(R/'baseline','validate-gradient',spec)
g=read(R/'baseline/gradient_validation.json')
assert all(q['relative_solution_error']<1e-9 for q in g['CPU_agreement'].values())
dump(R/'baseline/gradient.json',g)
search=GPUSearch()
try:grad,mean_grad=search.gradient(np.array(spec['initial_x_rad']))
finally:search.close()
complete=read(R/'baseline/gradient.json');assert complete['complete'] and np.isfinite(grad).all() and np.isfinite(mean_grad).all()
print(json.dumps(dict(stage='CPU_adjoint_and_boundary_FD_passed',wall_s=time.monotonic()-start,boundary_columns=complete.get('boundary_fd_columns',[]))),flush=True)
cfg=read(R/'baseline/config/case3d.json');state=R/'baseline/results/field'
mesh=ng.Mesh(str(state/'mesh.vol'));fes=ng.H1(mesh,order=4,dirichlet='outer');phi=ng.GridFunction(fes);phi.Load(str(state/'potential.sol'))
samples=dict(np.load(state/'ROI.npz'));inv=InverseSteel();state_checks=[];checks=[]
with ng.TaskManager():
 obs=Observation(mesh,fes,cfg,mapped_points=samples);values,rhs,B=obs.values_rhs(phi)
 native=np.asarray(field(mesh,phi,cfg,inv)(obs.mps)).reshape(-1,3);obs_error=float(np.linalg.norm(B-native)/np.linalg.norm(native));assert obs_error<1e-12
 direction=ng.GridFunction(fes);direction.Set(ng.x*ng.z+ng.y**2)
 direction_values=direction.vec.FV().NumPy();db=(obs.E@direction_values).reshape(-1,3)
 factor=np.linalg.norm(B)/np.linalg.norm(db);direction_values*=factor;db*=factor
 for eps in (1e-4,1e-5):
  plus=analyze(B+eps*db,obs.weights,obs.points,cfg['objective']);minus=analyze(B-eps*db,obs.weights,obs.points,cfg['objective'])
  for key,metric,unit in [('J','J',1.),('mean_T','mean_mT',.001)]:
   fd=(plus[metric]-minus[metric])*unit/(2*eps);exact=float(rhs[key].FV().NumPy()@direction_values)
   state_checks.append(dict(key=key,step=eps,relative_error=abs(fd-exact)/max(abs(exact),1e-15)))
 assert max(q['relative_error'] for q in state_checks if q['step']==1e-5)<1e-6
 motion=GeometryMotion(mesh,cfg,obs.elements);x=np.array(cfg['angles_rad']);d=np.random.default_rng(360104).normal(size=30)
 boundary=complete.get('boundary_fd_columns',[]);d[boundary]=0.;d/=np.linalg.norm(d)
 if abs(grad@d)<1e-7:
  d=grad.copy();d[boundary]=0.;d/=np.linalg.norm(d)
 hmax=2e-4
 while not valid(motion.template,x+hmax*d):
  if valid(motion.template,x-hmax*d):d=-d;break
  hmax*=.5;assert hmax>=2e-7,'No useful feasible mixed Taylor step'
 centers=np.array([np.mean([motion.coords[v.nr] for v in el.vertices],axis=0) for el in mesh.Elements(ng.VOL)])
 for h in (hmax,hmax/4):
  target=build(motion.template,x+h*d);deform=motion.make(target=x+h*d);G=np.asarray(ng.grad(deform)(mesh(*centers.T))).reshape(-1,3,3)
  determinant=float(np.linalg.det(G+np.eye(3)).min());assert determinant>.5
  ev=Events(R/'results'/f'initial_taylor_{h:.8f}');mesh.SetDeformation(deform)
  try:
   solved,result=solve(mesh,fes,target,backend='gpu',setup_backend='stock',initial=phi.vec,events=ev,save=False,reuse_residual=False)
   paired=(obs.E@solved.vec.FV().NumPy()).reshape(-1,3);actual=np.asarray(field(mesh,solved,target,inv)(obs.mps)).reshape(-1,3)
   assert np.linalg.norm(paired-actual)/np.linalg.norm(actual)<1e-12
   metrics=analyze(paired,obs.weights,obs.points,cfg['objective']);row=dict(step=h,min_jacobian=determinant,nonlinear_residual=result['nonlinear_relative_residual'],objectives={})
   for key,value,gradient in [('J',metrics['J'],grad),('mean_T',metrics['mean_mT']*.001,mean_grad)]:
    derivative=float(gradient@d);rem=value-values[key]-h*derivative
    row['objectives'][key]=dict(derivative=derivative,remainder=rem,relative_derivative_error=abs(rem/h)/max(abs(derivative),1e-15))
   checks.append(row);dump(R/'validation/initial_Taylor_partial.json',checks)
   print(json.dumps(dict(stage='mixed_ROI38_Taylor_point',**row)),flush=True)
  finally:mesh.UnsetDeformation();ev.close()
 for key in ('J','mean_T'):
  errors=[abs(q['objectives'][key]['remainder']) for q in checks]
  assert errors[0]/errors[1]>8,(key,errors)
  assert checks[1]['objectives'][key]['relative_derivative_error']<.03
report=dict(passed=True,utc=utc(),wall_s=time.monotonic()-start,CPU_agreement=g['CPU_agreement'],boundary_fd_validation=complete.get('boundary_fd_validation',[]),observation_field_relative_error=obs_error,state_derivative_checks=state_checks,mixed_direction=d.tolist(),Taylor_checks=checks,
 geometry_source_reuse='Unchanged104mm30variable physical kernels and bounds; previous full shared-angle residual sum and geometry tests retained in source. New ROI observation and physical mixed Taylor checked here. Upper-bound columns use independent inward remesh FD.',
 nonlinear_perturbation_solves=2,thresholds=dict(state_derivative=1e-6,adjoint_solution=1e-9,Taylor_remainder_ratio=8,Taylor_derivative=.03,boundary_step=.03,nonlinear=1e-12,coarse_symmetry=1e-12),precision_relaxed=False)
dump(R/'validation/initial_gradient_validation.json',report);dump(R/'validation/segmented_gradient_validation.json',report)
print(json.dumps(dict(stage='ROI38_physical_sensitivity_passed',wall_s=report['wall_s'])),flush=True)
