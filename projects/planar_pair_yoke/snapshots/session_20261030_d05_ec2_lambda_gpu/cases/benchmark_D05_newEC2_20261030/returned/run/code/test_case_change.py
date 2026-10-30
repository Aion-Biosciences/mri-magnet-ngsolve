from pathlib import Path
import json,ast,numpy as np
from design3d import build,valid,stencil
R=Path(__file__).resolve().parents[1]
t=json.loads((R/'config/geometry_template.json').read_text(encoding='utf8'));s=json.loads((R/'config/experiment.json').read_text(encoding='utf8'));x=np.array(s['initial_x_rad']);c=build(t,x);p=json.loads((R/'source/initial_physical_design_z40.json').read_text(encoding='utf8'))
err=max(float(np.max(abs(np.array(a['vertices_mm'])-np.array(b['vertices_mm'])))) for a,b in zip(c['layout']['solids'],p['layout']['solids']))
assert err<1e-12 and c['magnets']==p['magnets'] and c['steel']==p['steel']
assert c['ROI']['center_mm']==[0.,35.] and c['depth_mm']==60 and c['mean_floor_T']==.028
assert valid(t,x) and c['layout']['minimum_inner_clearance_mm']>=.5
for j in range(10):
 y,h=stencil(t,x,j,np.deg2rad(.25));assert valid(t,y)
for f in (R/'code').glob('*.py'):ast.parse(f.read_text(encoding='utf8'))
record=dict(passed=True,physical_polygon_max_difference_mm=err,physical_solids_magnetization_material_identical_within_float_roundoff=True,ROI_only_change_mm=[40,35],initial_angle_source='prior output/adopted_angles.json',outer_angle_deg=c['outer_angle_deg'],minimum_gap_mm=c['layout']['minimum_inner_clearance_mm'],mean_floor_mT=28,finite_difference_FEM_tests_performed=False)
(R/'validation/case_change_test.json').write_text(json.dumps(record,indent=2));print(json.dumps(record))
