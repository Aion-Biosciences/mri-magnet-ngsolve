from pathlib import Path
import os,sys,json,time,datetime,hashlib,traceback,csv,platform
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
R=Path(__file__).resolve().parent;os.chdir(R);sys.path.insert(0,str(R/'code'))
import numpy as np,ngsolve as ng,psutil
from importlib.metadata import version
from case_spec import read_case,layout,geometry_signature
from solve_initial import geometry
from engine42 import Engine42,emit,update_status
from symmetry import expand,magnetization_record
from affine_objective import value_and_derivative
from roi_evaluation import quadrature
def save(p,obj):
 tmp=p.with_suffix('.pending');tmp.write_text(json.dumps(obj,indent=2,allow_nan=False),encoding='utf8');os.replace(tmp,p)
def main():
 assert not (R/'results/initial_metrics.json').exists(),'Initial field already completed; do not repeat'
 c=read_case();o=json.loads((R/'config/optimization.json').read_text());gate=json.loads((R/'config/execution_gate.json').read_text())
 assert gate['FEM_released'] and not gate['optimization_released'] and o['mean_field_lower_bound_T'] is None
 assert not (R/'logs/INITIAL_FIELD_STARTED').exists(),'Check prior outcome before restarting'
 (R/'logs/INITIAL_FIELD_STARTED').write_text(datetime.datetime.now(datetime.timezone.utc).isoformat())
 ng.SetNumThreads(8);start=time.perf_counter();q=np.r_[-np.ones(9),np.zeros(9)];assert np.array_equal(expand(q),np.r_[-np.ones(18),np.zeros(18)])
 env={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'python':sys.version,'executable':sys.executable,'NGSolve':ng.__version__,'netgen':version('netgen-mesher'),'numpy':np.__version__,'platform':platform.platform(),'NGSolve_threads':8,'BLAS_thread_caps':1,'physical_cores':psutil.cpu_count(logical=False),'logical_cores':psutil.cpu_count(),'available_RAM_GiB':psutil.virtual_memory().available/2**30,'initialization':'zero potential cold; all inner source components -x at1','mean_floor_T':None,'optimization_authorized':False}
 save(R/'results/environment.json',env)
 with ng.TaskManager():
  emit('initial_mesh_start',materials_expected=24);t=time.perf_counter();mesh,areas=geometry(c,layout(c),.96,.65)
  assert len(mesh.GetMaterials())==24 and all(f'mag_inner_{i}' in mesh.GetMaterials() for i in range(18))
  path=R/'meshes/base/mesh.vol';mesh.ngmesh.Save(str(path));save(R/'meshes/base/metadata.json',{'materials':list(mesh.GetMaterials()),'areas_m2':areas,'mesh_s':time.perf_counter()-t,'elements':mesh.ne,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'geometry_signature':geometry_signature(c)})
  emit('initial_mesh_complete',elements=mesh.ne,mesh_s=time.perf_counter()-t)
  e=Engine42(initial_solution='');e.phase='initial_cold_only';state=e.state_solve(q,cold=True)
  assert state['final_relative_residual']<o['nonlinear_relative_residual'] or state.get('roundoff_limited_accepted') is True
  e.g.Save(str(R/'results/initial_field.pending.sol'));os.replace(R/'results/initial_field.pending.sol',R/'results/initial_field.sol')
  values=e.locations.evaluate_prepared(e.b,e.prepared,e.mesh,e.revision)
  J,m=value_and_derivative(values,e.w,**e.objective_kwargs);center=np.array(e.b(e.mesh(0,.040)))
  m.update(center_Bx_Bz_T=center.tolist(),center_Bmag_T=float(np.linalg.norm(center)),gradient_norm_T_per_m=float(np.hypot(m['gx_T_per_m'],m['gz_T_per_m'])),residual_RMS_T=float(np.sqrt(m['residual_variance_T2'])),slope_RMS_T=float(np.sqrt(m['slope_variance_T2'])),weighted_RMS_T=float(np.sqrt(J)*m['mean_B_T']),mean_field_lower_bound_T=None,mean_field_feasible=None,initial_only=True,optimization_performed=False,lambda_point4_reference_only=True,state_solve=state,ndof=e.fes.ndof,parameters=q.tolist(),magnetization=magnetization_record(q),geometry_signature=e.revision,ROI=c['ROI'],utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),elapsed_s=time.perf_counter()-start)
  save(R/'results/initial_metrics.json',m);emit('initial_field_ready',center_mT=m['center_Bmag_T']*1e3,mean_mT=m['mean_B_T']*1e3,gz_T_m=m['gz_T_per_m'],residual_RMS_ppm=m['residual_RMS_ppm'],total_RMS_ppm=m['RMS_ppm'],weighted_RMS_ppm=m['weighted_RMS_ppm'],residual=state['final_relative_residual'])
  np.savez_compressed(R/'output/ROI_quadrature.npz',x_mm=e.x,z_mm=e.z,weights=e.w,BxBz_T=values)
  x,z,w=quadrature(c['ROI'],nradius=150,nangle=600);v=e.locations.evaluate(e.b,e.mesh,(x,z),e.revision,.001)
  _,dense=value_and_derivative(v,w,coordinates_mm=np.stack((x,z),axis=-1),center_mm=[0.,40.],slope_weight=.4)
  save(R/'results/quadrature_check.json',{'same_saved_field':True,'base_points':int(e.w.size),'denser_points':int(w.size),'denser_metrics':dense,'mean_difference_T':dense['mean_B_T']-m['mean_B_T'],'RMS_ppm_difference':dense['RMS_ppm']-m['RMS_ppm'],'residual_RMS_ppm_difference':dense['residual_RMS_ppm']-m['residual_RMS_ppm'],'not_mesh_or_boundary_convergence_test':True})
  x,z=np.meshgrid(np.linspace(-48,48,721),np.linspace(-12,52,481));v=e.locations.evaluate(e.b,e.mesh,(x,z),e.revision,.001)
  np.savez_compressed(R/'output/initial_field_map.npz',x_mm=x,z_mm=z,BxBz_T=v)
  x,z=np.meshgrid(np.array([.1,.5,1.,2.5,5.]),np.array([39.,39.8,40.,40.2,41.]));plus=e.locations.evaluate(e.b,e.mesh,(x,z),e.revision,.001);minus=e.locations.evaluate(e.b,e.mesh,(-x,z),e.revision,.001)
  save(R/'results/field_symmetry.json',{'raw_full_domain_field_no_averaging':True,'max_Bx_even_defect_T':float(np.max(abs(plus[...,0]-minus[...,0]))),'max_Bz_odd_defect_T':float(np.max(abs(plus[...,1]+minus[...,1]))),'max_magnitude_defect_T':float(np.max(abs(np.linalg.norm(plus,axis=-1)-np.linalg.norm(minus,axis=-1))))})
  assert e.state_solve_calls==1 and e.gradient_evaluations==0
  save(R/'results/completion.json',{'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'initial_field_completed':True,'FEM_solve_count':1,'gradient_evaluations':0,'optimization_started':False,'mean_floor_T':None,'waiting_for':'User mean-field lower bound and optimization condition confirmation','wall_s':time.perf_counter()-start})
  update_status(stage='INITIAL_FIELD_COMPLETE_WAITING_MEAN_FLOOR',mean_mT=m['mean_B_T']*1e3,optimization_started=False)
if __name__=='__main__':
 try:main()
 except Exception:
  (R/'logs/initial_failure.txt').write_text(traceback.format_exc(),encoding='utf8');raise
