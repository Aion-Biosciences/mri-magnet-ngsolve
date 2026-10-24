"""Lightweight geometry/configuration contract check; no FEM solve."""
import json,hashlib,ast
from pathlib import Path
from case_spec import read_case,layout
R=Path(__file__).resolve().parents[1]
def main():
 c=read_case();old=json.loads((R/'inputs/previous_config_case.json').read_text());t=json.loads((R/'config/trial.json').read_text());seed=json.loads((R/'inputs/previous_checkpoints_best.json').read_text());plan=layout(c)
 checks={k:c[k]==old[k] for k in ['geometry_mm','steel','magnet','formulation','physical_depth_mm','ROI']}
 checks.update(fixed_body=c['angles']['mode']=='magnetization_only' and c['angles']['shape_angles_deg_initial']==[0]*8,
   no_symmetry=c['angles']['symmetry_constraint'] is None,bounds=t['height_bounds_mm']==[10.,70.] and t['strength_bounds']==[0,3],
   exact_source_components=t['initial_parameters']==seed['components_xz'],exact_source_angles=t['initial_angles_deg']==seed['angles_deg'],exact_source_strengths=t['initial_strengths']==seed['strengths'],
   exact_source_height=t['initial_z_mm']==seed['z_mm'] and abs(seed['z_mm']-45.)<1e-8,tolerance_preserved=t['provisional_physical_gradient_tolerance_T_per_mm']==json.loads((R/'inputs/previous_config_trial.json').read_text())['provisional_physical_gradient_tolerance_T_per_mm'],
   iteration_cap=t['iteration_budget_total']==30,minimum_clearance=plan['minimum_inner_clearance_mm']>=1.5-1e-10)
 errors=[]
 for p in (R/'code').glob('*.py'):
  try:ast.parse(p.read_text(encoding='utf-8'))
  except SyntaxError as ex:errors.append(str(ex))
 output=dict(checks=checks,syntax_errors=errors,passed=all(checks.values()) and not errors)
 (R/'results/geometry_parameter_tests.json').write_text(json.dumps(output,indent=2));assert output['passed'],output
 print(json.dumps(output))
if __name__=='__main__':main()
