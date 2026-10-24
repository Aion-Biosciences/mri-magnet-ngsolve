"""Scope/geometry and source-seed contract; no FEM calculation."""
import json,ast
from pathlib import Path
from case_spec import read_case,layout
R=Path(__file__).resolve().parents[1]
def main():
 c=read_case();old=json.loads((R/'inputs/previous_config_case.json').read_text());t=json.loads((R/'config/trial.json').read_text());seed=json.loads((R/'inputs/previous_checkpoints_best.json').read_text());plan=layout(c);g=c['geometry_mm']
 checks={k:c[k]==old[k] for k in ['steel','magnet','formulation','physical_depth_mm','ROI']}
 checks.update(A80=g['A']==80,main_left=g['main_left']==[-40.,0.,-20.,10.],main_right=g['main_right']==[20.,0.,40.,10.],yoke=g['yoke']==[-40.,-5.,40.,0.],inner_positions_unchanged=g['inner_centers_xz_mm']==old['geometry_mm']['inner_centers_xz_mm'],inner_size=g['inner_size']==3,body_fixed=c['angles']['shape_angles_deg_initial']==[0]*8,no_symmetry=c['angles']['symmetry_constraint'] is None,source_components=t['initial_parameters']==seed['components_xz'],source_angles=t['initial_angles_deg']==seed['angles_deg'],source_strengths=t['initial_strengths']==seed['strengths'],previous_height=t['previous_z_mm']==seed['z_mm'],height_bounds=t['height_bounds_mm']==[10.,70.],strength_bounds=t['strength_bounds']==[0,3],tolerance_unchanged=t['provisional_physical_gradient_tolerance_T_per_mm']==json.loads((R/'inputs/previous_config_trial.json').read_text())['provisional_physical_gradient_tolerance_T_per_mm'],iteration_cap=t['iteration_budget_total']==30,minimum_clearance=plan['minimum_inner_clearance_mm']>=1.5-1e-10)
 errors=[]
 for p in (R/'code').glob('*.py'):
  try:ast.parse(p.read_text(encoding='utf-8'))
  except SyntaxError as ex:errors.append(str(ex))
 out=dict(checks=checks,syntax_errors=errors,passed=all(checks.values()) and not errors)
 (R/'results/geometry_parameter_tests.json').write_text(json.dumps(out,indent=2));assert out['passed'],out;print(json.dumps(out))
if __name__=='__main__':main()
