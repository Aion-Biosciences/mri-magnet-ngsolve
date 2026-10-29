from pathlib import Path
import json,math,ast
import numpy as np
from design3d import build,valid,stencil,constraints,LO,HI
R=Path(__file__).resolve().parents[1]
t=json.loads((R/'config/geometry_template.json').read_text());s=json.loads((R/'config/experiment.json').read_text());x=np.array(s['initial_x_rad']);c=build(t,x);b=json.loads((R/'baseline/case3d.json').read_text())
err=max(abs(a-bb) for p,q in zip(c['layout']['solids'],b['layout']['solids']) for u,v in zip(p['vertices_mm'],q['vertices_mm']) for a,bb in zip(u,v));assert err<1e-12
assert c['magnets']==b['magnets'] and c['ROI']==b['ROI'] and c['steel']==b['steel']
assert c['mean_floor_T']==.028 and s['depth_mm']==60 and c['ROI']['center_mm']==[0.,40.]
assert valid(t,x)
steps=[]
for j in range(10):
 y,h=stencil(t,x,j,math.radians(.25));assert valid(t,y);build(t,y);steps.append(math.degrees(h))
bad=x.copy();bad[-1]=HI+.01;assert not valid(t,bad)
assert abs(12-20*math.sin(HI)-3)<1e-12
# Scaling and paired symmetry checks do not execute any FEM.
for p in t['symmetry']['pairs']:
 angles=c['layout']['magnetization_angles_deg'];assert abs(angles[p['left_index_0based']]+angles[p['right_index_0based']])<1e-12
for p in (R/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
result={'passed':True,'physical_polygon_difference_mm':err,'identical_magnetization_material_ROI':True,'stencil_steps_deg':steps,'invalid_angle_rejected':True,'mean_floor_T':.028,'variables':10,'no_FEM_run_by_tests':True}
(R/'validation/setup_tests.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
