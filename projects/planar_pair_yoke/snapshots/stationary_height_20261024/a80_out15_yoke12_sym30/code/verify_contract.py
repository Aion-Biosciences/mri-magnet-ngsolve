"""Pure geometry, initialization and 31-variable LR-reduction tests. No FEM."""
from pathlib import Path
import ast,json
import numpy as np
from case_spec import read_case,layout
from symmetry import pairs,expand,expansion_matrix,magnetization_record
R=Path(__file__).resolve().parents[1]
def read(p):return json.loads((R/p).read_text(encoding='utf-8'))
def main():
 c=read_case();old=read('inputs/previous_config_case.json');t=read('config/trial.json');plan=layout(c);g=c['geometry_mm'];o=read('config/optimization.json');seed=read('inputs/previous_checkpoints_best.json')
 checks={k:c[k]==old[k] for k in ['steel','formulation','physical_depth_mm','ROI','numerics','magnet']}
 checks.update(inner_count=g['inner_count']==30,inner_size=g['inner_size']==3,body_fixed=c['angles']['shape_angles_deg_initial']==[0]*30,pair_count=len(pairs())==15,full_domain=c['symmetry']['full_domain_FEM'],height_bounds=t['height_bounds_mm']==[10.,70.],strength_bounds=t['strength_bounds']==[0,3],tolerance_unchanged=t['provisional_physical_gradient_tolerance_T_per_mm']==read('inputs/previous_config_trial.json')['provisional_physical_gradient_tolerance_T_per_mm'],iteration_cap=t['iteration_budget_total']==30,clearance=plan['minimum_inner_clearance_mm']>=1.5-1e-10,new_mesh=o['initial_solution'] is None,reduced_31=o['state_parameter_count']==30 and o['active_optimization_parameter_count']==31 and o['full_source_parameter_count']==60,all_nonzero=min(t['initial_strengths'])>0)
 checks['lower24_geometry_unchanged']=g['inner_centers_xz_mm'][:24]==old['geometry_mm']['inner_centers_xz_mm']
 checks['new_row21']=g['inner_centers_xz_mm'][24:]==[[x,21.] for x in [-49/3,-11.75,-43/6,43/6,11.75,49/3]]
 for key in ['yoke','main_left_polygon','main_right_polygon','steel_polygon','steel_wedge_left','steel_wedge_right','main_rotation_deg','steel_total_area_mm2']:
  checks[key+'_unchanged']=g[key]==old['geometry_mm'][key]
 checks['main_fixed_strength']=c['strengths']['main_fixed']==[1,1]
 checks['connected_steel']=plan['steel_connected_single_domain'] and abs(plan['steel_area_mm2']-1060)<1e-9
 oldq=np.array(seed['components_xz']);expected=np.r_[oldq[:12],oldq[9:12],oldq[12:],oldq[21:24]]
 checks['exact_initial_source_components']=np.array_equal(np.array(t['initial_parameters']),expected)
 checks['exact_old24_angles']=t['initial_angles_deg'][:24]==seed['angles_deg']
 checks['new6_angles_copy_fourth_row']=t['initial_angles_deg'][24:]==seed['angles_deg'][18:24]
 checks['exact_initial_strengths']=t['initial_strengths']==seed['strengths']+seed['strengths'][18:24]
 q=np.array(t['initial_parameters']);v=expand(q);rec=magnetization_record(q)
 checks['correct_dimensions']=q.shape==(30,) and v.shape==(60,) and len(rec['angles_deg'])==30 and len(rec['pair_angles_deg'])==15
 for p in pairs():
  l,r=p['left_index_0based'],p['right_index_0based']
  assert g['inner_centers_xz_mm'][l]==[-p['abs_x_mm'],p['z_mm']] and g['inner_centers_xz_mm'][r]==[p['abs_x_mm'],p['z_mm']]
  assert v[l]==v[r] and v[30+l]==-v[30+r] and rec['strengths'][l]==rec['strengths'][r]
 checks['exact_pair_sources']=True
 checks['full_seed_reconstruction']=np.allclose(rec['angles_deg'],c['angles']['magnetization_angles_deg_initial'],atol=2e-13,rtol=0)
 checks['zero_source_finite']=np.all(np.isfinite(expand(np.zeros(30))))
 e=expansion_matrix();d=np.linspace(-.31,.49,30);d/=np.linalg.norm(d);h=1e-5;weights=np.linspace(.4,1.7,60)
 def fun(p):return float(np.sum(weights*np.sin(expand(p))**2))
 exact=float((weights*np.sin(2*v))@e@d);fd=(fun(q+h*d)-fun(q-h*d))/(2*h)
 checks['chain_rule_full_to_reduced']=abs(fd-exact)<1e-8
 checks['each_reduced_source_has_two_magnets']=np.all(np.sum(abs(e),axis=0)==2)
 checks['independent_pairs']=np.linalg.matrix_rank(e)==30
 errors=[]
 for p in (R/'code').glob('*.py'):
  try:ast.parse(p.read_text(encoding='utf-8'))
  except SyntaxError as ex:errors.append(str(ex))
 result=dict(checks={k:bool(v) for k,v in checks.items()},syntax_errors=errors,passed=bool(all(checks.values()) and not errors),minimum_gap_mm=plan['minimum_inner_clearance_mm'],convex_pair_checks=plan['convex_pair_checks'],chain_rule_absolute_error=abs(fd-exact),full_parameter_dimension=60,reduced_source_dimension=30,total_variables=31,mesh_half_domain=False)
 (R/'results/geometry_parameter_tests.json').write_text(json.dumps(result,indent=2));assert result['passed'],result
 np.savetxt(R/'config/full_source_expansion_matrix.csv',e,delimiter=',',fmt='%d')
 print(json.dumps(result))
if __name__=='__main__':main()
