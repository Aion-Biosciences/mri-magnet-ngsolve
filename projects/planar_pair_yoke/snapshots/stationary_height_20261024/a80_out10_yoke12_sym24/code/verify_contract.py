"""Pure geometry and LR reduction tests. No FEM solve."""
from pathlib import Path
import ast,json
import numpy as np
from case_spec import read_case,layout
from symmetry import pairs,expand,expansion_matrix,magnetization_record
R=Path(__file__).resolve().parents[1]
def read(p):return json.loads((R/p).read_text())
def main():
 c=read_case();old=read('inputs/previous_config_case.json');t=read('config/trial.json');plan=layout(c);g=c['geometry_mm'];o=read('config/optimization.json')
 checks={k:c[k]==old[k] for k in ['steel','formulation','physical_depth_mm','ROI','numerics']}
 checks.update(main_left=len(g['main_left_polygon'])==4,main_right=len(g['main_right_polygon'])==4,yoke=g['yoke']==[-40.,-12.,40.,0.],inner_count=g['inner_count']==24,inner_size=g['inner_size']==3,body_fixed=c['angles']['shape_angles_deg_initial']==[0]*24,pair_count=len(pairs())==12,full_domain=c['symmetry']['full_domain_FEM'],height_bounds=t['height_bounds_mm']==[10.,70.],strength_bounds=t['strength_bounds']==[0,3],tolerance_unchanged=t['provisional_physical_gradient_tolerance_T_per_mm']==read('inputs/previous_config_trial.json')['provisional_physical_gradient_tolerance_T_per_mm'],iteration_cap=t['iteration_budget_total']==30,clearance=plan['minimum_inner_clearance_mm']>=1.5-1e-10,new_mesh=o['initial_solution'] is None,reduced_25=o['state_parameter_count']==24 and o['active_optimization_parameter_count']==25,all_nonzero=min(t['initial_strengths'])>0)
 checks['inner_geometry_unchanged']=g['inner_centers_xz_mm']==old['geometry_mm']['inner_centers_xz_mm']
 checks['yoke_body_unchanged']=g['yoke']==old['geometry_mm']['yoke']
 checks['material_strengths_unchanged']=all(c['magnet'][k]==old['magnet'][k] for k in ['name','mur','Hc_A_m']) and c['strengths']['main_fixed']==[1,1]
 checks['only_fixed_main_tilt']=g['main_rotation_deg']==[10.,-10.] and c['magnet']['main_magnetization_angles_deg']==[100.,260.]
 checks['connected_steel']=plan['steel_connected_single_domain'] and abs(plan['steel_area_mm2']-1028.4040286651336)<1e-9
 checks['main_source_reflection']=c['magnet']['main_left_direction_xz'][0]==c['magnet']['main_right_direction_xz'][0] and c['magnet']['main_left_direction_xz'][1]==-c['magnet']['main_right_direction_xz'][1]
 checks['exact_saved_initial_components']=t['initial_parameters']==read('inputs/previous_checkpoints_best.json')['components_xz']
 q=np.array(t['initial_parameters']);v=expand(q);rec=magnetization_record(q)
 for p in pairs():
  l,r=p['left_index_0based'],p['right_index_0based']
  assert g['inner_centers_xz_mm'][l]==[-p['abs_x_mm'],p['z_mm']] and g['inner_centers_xz_mm'][r]==[p['abs_x_mm'],p['z_mm']]
  assert v[l]==v[r] and v[24+l]==-v[24+r] and rec['strengths'][l]==rec['strengths'][r]
 checks['exact_pair_sources']=True
 checks['full_seed_reconstruction']=np.allclose(rec['angles_deg'],c['angles']['magnetization_angles_deg_initial'],atol=2e-13,rtol=0)
 e=expansion_matrix();d=np.linspace(-.31,.49,24);d/=np.linalg.norm(d);h=1e-5;weights=np.linspace(.4,1.7,48)
 def fun(p):return float(np.sum(weights*np.sin(expand(p))**2))
 exact=float((weights*np.sin(2*v))@e@d);fd=(fun(q+h*d)-fun(q-h*d))/(2*h)
 checks['chain_rule_full_to_reduced']=abs(fd-exact)<1e-8
 checks['each_reduced_source_has_two_magnets']=np.all(np.sum(abs(e),axis=0)==2)
 checks['independent_pairs']=np.linalg.matrix_rank(e)==24
 circular=np.angle(np.exp(1j*np.deg2rad(-179))+np.exp(1j*np.deg2rad(179)))
 checks['periodic_mean_180_wrap']=abs(abs(np.rad2deg(circular))-180)<1e-12
 errors=[]
 for p in (R/'code').glob('*.py'):
  try:ast.parse(p.read_text(encoding='utf-8'))
  except SyntaxError as ex:errors.append(str(ex))
 result=dict(checks={k:bool(v) for k,v in checks.items()},syntax_errors=errors,passed=bool(all(checks.values()) and not errors),minimum_gap_mm=plan['minimum_inner_clearance_mm'],chain_rule_absolute_error=abs(fd-exact),full_parameter_dimension=48,reduced_source_dimension=24,total_variables=25,mesh_half_domain=False)
 (R/'results/geometry_parameter_tests.json').write_text(json.dumps(result,indent=2));assert result['passed'],result
 np.savetxt(R/'config/full_source_expansion_matrix.csv',e,delimiter=',',fmt='%d')
 print(json.dumps(result))
if __name__=='__main__':main()
