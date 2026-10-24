"""New twelve-magnet scope, geometry, dimensional and seed checks; no FEM solve."""
import json,ast,math
from pathlib import Path
from case_spec import read_case,layout
R=Path(__file__).resolve().parents[1]
def read(p):return json.loads((R/p).read_text(encoding='utf-8'))
def main():
 c=read_case();old=read('inputs/previous_config_case.json');t=read('config/trial.json');seed=read('inputs/previous_checkpoints_best.json');plan=layout(c);g=c['geometry_mm'];o=read('config/optimization.json')
 checks={k:c[k]==old[k] for k in ['steel','magnet','formulation','physical_depth_mm','ROI','numerics']}
 checks.update(A80=g['A']==80,main_left=g['main_left']==[-40.,0.,-20.,10.],main_right=g['main_right']==[20.,0.,40.,10.],yoke=g['yoke']==[-40.,-5.,40.,0.],original8_positions_unchanged=g['inner_centers_xz_mm'][:8]==old['geometry_mm']['inner_centers_xz_mm'],new4_positions=g['inner_centers_xz_mm'][8:]==[[-11.75,3.],[-43/6,3.],[43/6,3.],[11.75,3.]],inner_count=g['inner_count']==12,inner_size=g['inner_size']==3,body_fixed=c['angles']['shape_angles_deg_initial']==[0]*12,no_symmetry=c['angles']['symmetry_constraint'] is None,source_angles=t['initial_angles_deg'][:8]==seed['angles_deg'],source_strengths_roundoff_only=max(abs(a-b) for a,b in zip(t['initial_strengths'][:8],seed['strengths']))<1.2e-9,new_nonzero=all(s>0 for s in t['initial_strengths']),previous_height=t['previous_z_mm']==seed['z_mm'],height_bounds=t['height_bounds_mm']==[10.,70.],strength_bounds=t['strength_bounds']==[0,3],tolerance_unchanged=t['provisional_physical_gradient_tolerance_T_per_mm']==read('inputs/previous_config_trial.json')['provisional_physical_gradient_tolerance_T_per_mm'],iteration_cap=t['iteration_budget_total']==30,minimum_clearance=plan['minimum_inner_clearance_mm']>=1.5-1e-10,dimensions=o['state_parameter_count']==24 and o['active_optimization_parameter_count']==25 and len(t['initial_parameters'])==24,new_mesh_required=o['initial_solution'] is None)
 errors=[]
 for p in (R/'code').glob('*.py'):
  try:ast.parse(p.read_text(encoding='utf-8'))
  except SyntaxError as ex:errors.append(str(ex))
 out=dict(checks=checks,syntax_errors=errors,passed=all(checks.values()) and not errors,minimum_gap_mm=plan['minimum_inner_clearance_mm'])
 (R/'results/geometry_parameter_tests.json').write_text(json.dumps(out,indent=2));assert out['passed'],out;print(json.dumps(out))
if __name__=='__main__':main()
