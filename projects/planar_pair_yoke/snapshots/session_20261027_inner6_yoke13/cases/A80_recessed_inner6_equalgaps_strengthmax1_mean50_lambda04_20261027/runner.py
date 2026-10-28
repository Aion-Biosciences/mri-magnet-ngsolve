"""Headless local phases. Run from this case folder; no infrastructure access."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
import argparse,json,sys,time,hashlib,traceback
from pathlib import Path
R=Path(__file__).resolve().parent;os.chdir(R);sys.path.insert(0,str(R/'code'))
import numpy as np,ngsolve as ng,psutil
from case_spec import read_case,layout
from solve_initial import geometry
from homogeneity_engine import HomogeneityEngine
from affine_objective import value_and_derivative
from material_law import steel_statistics
from roi_evaluation import quadrature
from symmetry import expand,magnetization_record,measure_field_symmetry
def load(p):return json.loads(p.read_text(encoding='utf8'))
def save(p,d):
 t=p.with_suffix('.pending');t.write_text(json.dumps(d,indent=2,allow_nan=False)+'\n',encoding='utf8');os.replace(t,p)
def mesh(label):
 c=read_case();folder=R/'meshes'/label;folder.mkdir(exist_ok=False)
 h,L={'base':(.65,.96),'refined':(.5,.96),'expanded':(.65,1.92)}[label]
 t=time.perf_counter();m,areas=geometry(c,layout(c),L,h);m.ngmesh.Save(str(folder/'mesh.vol'))
 assert len(m.GetMaterials())==12 and all(f'mag_inner_{i}' in m.GetMaterials() for i in range(6))
 dof=ng.H1(m,order=3,dirichlet='outer').ndof
 d=dict(label=label,mesh_s=time.perf_counter()-t,ndof=dof,elements=m.ne,areas=areas,materials=list(m.GetMaterials()),h_factor=h,L_m=L,sha256=hashlib.sha256((folder/'mesh.vol').read_bytes()).hexdigest())
 save(folder/'metadata.json',d);print(json.dumps(d),flush=True)
def baseline():
 c=read_case();o=load(R/'config/optimization.json');q=np.array(o['initial_parameters']);assert len(q)==6
 e=HomogeneityEngine(initial_solution='');e.phase='baseline';J,g,r=e.evaluate_uniformity(q,gradient=True,cold=True)
 e.g.Save(str(R/'results/initial_savedmesh.sol'));floor=.050;assert o['mean_floor_definition']=='fixed_absolute_0.050_T'
 o.update(mean_field_lower_bound_T=floor,mean_floor_fixed_from_initial=False,objective_scale=1/J,initial_solution='results/initial_savedmesh.sol',execution_released=True)
 c['mean_floor_rule'].update(initial_mean_B_T=r['mean_B_T'],fixed_floor_T=floor,initial_center_B_T=r['center_Bmag_T'])
 save(R/'config/optimization.json',o);save(R/'config/case.json',c)
 r.update(mean_field_lower_bound_T=floor,mean_field_margin_T=r['mean_B_T']-floor,mean_field_feasible=r['mean_B_T']>=floor,baseline_definition='Cold configured initial magnetizations inherited previous up1.5lambda0.4 final angles with strengths clipped to1, on equalgap geometry, total B including main magnets and nonlinear steel',source_gradient=g.tolist())
 save(R/'results/initial_metrics.json',r)
 print(json.dumps({'event':'baseline_complete','center_mT':r['center_Bmag_T']*1e3,'mean_mT':r['mean_B_T']*1e3,'fixed_floor_mT':floor*1e3,'weighted_RMS_ppm':r['weighted_RMS_ppm'],'residual':r['state_solve']['final_relative_residual']}),flush=True)
def gradient():
 o=load(R/'config/optimization.json');q=np.array(o['initial_parameters']);e=HomogeneityEngine();e.phase='directional_validation'
 J,g,r=e.evaluate_uniformity(q,gradient=True);gm=np.array(r['sensitivity']['mean_source_gradient'])
 d=np.array([.31,-.27,.41,.23,-.38,.67]);d/=np.linalg.norm(d);rows=[]
 for h in [1e-3,5e-4]:
  jp,_,rp=e.evaluate_uniformity(q+h*d,gradient=False);jm,_,rm=e.evaluate_uniformity(q-h*d,gradient=False)
  fd=(jp-jm)/(2*h);fm=(rp['mean_B_T']-rm['mean_B_T'])/(2*h);exact=float(g@d);em=float(gm@d)
  rows.append(dict(h=h,objective_FD=fd,objective_implicit=exact,objective_abs_error=abs(fd-exact),objective_rel_error=abs(fd-exact)/max(abs(exact),1e-12),mean_FD_T=fm,mean_implicit_T=em,mean_abs_error_T=abs(fm-em),mean_rel_error=abs(fm-em)/max(abs(em),1e-12)))
 passed=all((x['objective_abs_error']<2e-8 or x['objective_rel_error']<1e-4) and (x['mean_abs_error_T']<1e-8 or x['mean_rel_error']<2e-4) for x in rows)
 out=dict(passed=passed,direction=d.tolist(),checks=rows,objective_and_mean_constraint_tested=True);save(R/'results/gradient_validation.json',out);print(json.dumps(out),flush=True);assert passed
def restore():
 import shutil
 from constraint_tools import source,polar,chain,diagnostics
 o=load(R/'config/optimization.json');opt=load(R/'results/optimizer_result.json');returned=opt.get('optimizer_returned_polar_parameters');p=np.array(returned) if returned is not None else polar(np.array(load(R/'results/selected_candidate.json')['parameters']));p0=p.copy();q=source(p)
 shutil.copy2(R/'results/selected_candidate.json',R/'reference/pre_restoration_selected_candidate.json')
 e=HomogeneityEngine(initial_solution='results/final_selected_warm.sol');e.phase='documented_feasibility_restoration'
 J,g,r=e.evaluate_uniformity(q,gradient=True);gm=np.array(r['sensitivity']['mean_source_gradient']);raw=dict(record=r,polar_parameters=p.tolist(),KKT=diagnostics(p,g,gm,r['mean_B_T'],o['objective_scale'],o['mean_field_lower_bound_T']))
 save(R/'results/raw_optimizer_endpoint.json',raw);e.g.Save(str(R/'results/raw_optimizer_endpoint.sol'))
 target=o['mean_field_lower_bound_T']+5e-5;steps=[]
 for k in range(3):
  if r['mean_B_T']>=target-1e-9:break
  direction=chain(p,gm)[:3];den=float(direction@direction);assert den>1e-14
  change=(target-r['mean_B_T'])*direction/den;assert np.max(abs(change))<.05
  p[:3]+=change;q=source(p);J,g,r=e.evaluate_uniformity(q,gradient=True);gm=np.array(r['sensitivity']['mean_source_gradient'])
  steps.append(dict(delta_angles_rad=change.tolist(),mean_B_T=r['mean_B_T'],weighted_RMS_ppm=r['weighted_RMS_ppm']))
 assert r['mean_B_T']>=o['mean_field_lower_bound_T'] and r['strength_constraints_passed']
 previous=load(R/'reference/pre_restoration_selected_candidate.json')
 reason='SLSQP endpoint below hard floor; angle-only numerical feasibility correction' if raw['record']['mean_B_T']<o['mean_field_lower_bound_T'] else 'Angle-only numerical reserve for independent mesh/boundary feasibility checks'
 record=dict(reason=reason,requested_floor_unchanged_T=o['mean_field_lower_bound_T'],numerical_target_mean_T=target,raw_endpoint=raw,previous_best_feasible_weighted_RMS_ppm=previous['record']['weighted_RMS_ppm'],weighted_objective_change_from_previous_best=J-previous['record']['weighted_objective'],steps=steps,total_angle_change_deg=np.rad2deg(p[:3]-p0[:3]).tolist(),strengths_unchanged=True,corrected_record=r)
 save(R/'results/feasibility_restoration.json',record);save(R/'results/selected_candidate.json',dict(parameters=q.tolist(),record=r,selection='Angle-corrected SLSQP endpoint, same hard floor plus documented numerical reserve',KKT=diagnostics(p,g,gm,r['mean_B_T'],o['objective_scale'],o['mean_field_lower_bound_T'])))
 e.g.Save(str(R/'results/final_adopted_warm.sol'))
 print(json.dumps({'event':'restoration_complete','mean_mT':r['mean_B_T']*1e3,'weighted_RMS_ppm':r['weighted_RMS_ppm'],'margin_mT':r['mean_field_margin_T']*1e3,'angle_change_deg':record['total_angle_change_deg']}),flush=True)
def validate(label):
 started=time.perf_counter();c=read_case();o=load(R/'config/optimization.json');sel=load(R/'results/selected_candidate.json');q=np.array(sel['parameters'])
 e=HomogeneityEngine(initial_solution='');e.phase='validation_'+label
 J,_,r=e.evaluate_uniformity(q,gradient=False,cold=True);e.g.Save(str(R/'results/final_cold.sol'))
 vals=e.locations.evaluate_prepared(e.b,e.prepared,e.mesh,e.revision);cx,cz=c['ROI']['center_mm'];rx=c['ROI']['width_mm']/2;rz=c['ROI']['thickness_mm']/2
 phi=np.linspace(0,2*np.pi,1200,endpoint=False);bound=e.locations.evaluate(e.b,e.mesh,(cx+rx*np.cos(phi),cz+rz*np.sin(phi)),e.revision,.001)
 mag=np.r_[np.linalg.norm(vals,axis=-1).ravel(),np.linalg.norm(bound,axis=-1)]
 r.update(label=label,ndof=e.fes.ndof,sampled_p2p_mean_ppm=float(np.ptp(mag)/r['mean_B_T']*1e6),sampled_min_mT=float(mag.min()*1e3),sampled_max_mT=float(mag.max()*1e3),symmetry=measure_field_symmetry(e,cz))
 x,z,w=quadrature(c['ROI'],nradius=150,nangle=600);v=e.locations.evaluate(e.b,e.mesh,(x,z),e.revision,.001)
 _,qm=value_and_derivative(v,w,coordinates_mm=np.stack((x,z),axis=-1),center_mm=c['ROI']['center_mm'],slope_weight=o['slope_weight']);r['denser_quadrature_metrics']=qm
 if label=='base':
  grad,gt=e.objective_gradient(vals);from constraint_tools import polar,diagnostics
  r['KKT']=diagnostics(polar(q),grad,np.array(gt['mean_source_gradient']),r['mean_B_T'],o['objective_scale'],o['mean_field_lower_bound_T'])
  x,z=np.meshgrid(np.linspace(-47,47,601),np.linspace(-10,55,421));v=e.locations.evaluate(e.b,e.mesh,(x,z),e.revision,.001);np.savez_compressed(R/'results/field_map.npz',x_mm=x,z_mm=z,vectors=v)
 x,z=np.meshgrid(np.linspace(-rx,rx,401),np.linspace(cz-rz,cz+rz,121));v=e.locations.evaluate(e.b,e.mesh,(x,z),e.revision,.001);np.savez_compressed(R/'results/ROI_map.npz',x_mm=x,z_mm=z,vectors=v,mask=(x/rx)**2+((z-cz)/rz)**2<=1)
 r['wall_s']=time.perf_counter()-started;save(R/'results/validation.json',r)
 print(json.dumps({'event':'validation_complete','label':label,'mean_mT':r['mean_B_T']*1000,'margin_mT':r['mean_field_margin_T']*1000,'weighted_RMS_ppm':r['weighted_RMS_ppm'],'residual_RMS_ppm':r['residual_RMS_ppm'],'FEM_residual':r['state_solve']['final_relative_residual'],'wall_s':r['wall_s']}),flush=True)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('phase',choices=['mesh','baseline','gradient','optimize','restore','validate']);ap.add_argument('--label',default='base',choices=['base','refined','expanded']);ap.add_argument('--threads',type=int,default=8);a=ap.parse_args()
 ng.SetNumThreads(a.threads)
 with ng.TaskManager():
  if a.phase=='mesh':mesh(a.label)
  elif a.phase=='baseline':baseline()
  elif a.phase=='gradient':gradient()
  elif a.phase=='restore':restore()
  elif a.phase=='optimize':
   import run_mean_constrained;run_mean_constrained.main()
  else:validate(a.label)
if __name__=='__main__':
 try:main()
 except Exception:
  (R/'logs/failure_latest.txt').write_text(traceback.format_exc(),encoding='utf8');raise
