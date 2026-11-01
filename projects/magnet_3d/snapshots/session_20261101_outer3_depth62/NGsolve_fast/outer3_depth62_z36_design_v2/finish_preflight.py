"""Finalize descriptive metadata and verify all drivers before any field solve."""
import ast,json,sys,math
from pathlib import Path
import numpy as np
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent
R=P/'runs/opt_outer3_depth62_z36_20261101_v2'
assert not (R/'validation/stage_initial.begin').exists()
sys.path.insert(0,str(R/'code'))
from outer_geometry import derive
from design3d import parent_angles
read=lambda p:json.loads(p.read_text(encoding='utf8'))
spec=read(R/'config/experiment.json');t=read(R/'config/geometry_template.json');x=spec['initial_x_rad']
t=derive(t,math.degrees(x[28]),np.rad2deg(parent_angles(t,x,'center')).tolist(),check=False)
t['status']='AUTHORIZED_INNER27_OUTER3_INDEPENDENT_DEPTH62_ROI_Z36'
t['yoke_connection']='One connected steel material: three constant 20 mm prisms with conforming tetrahedral partitions in the two 1 mm gaps; continuous piecewise-planar triangular boundary connections.'
t['yoke_connection']+=' Left-right mirrored boundary diagonals are enforced and independently checked.'
t['outer_angle']['initial_degrees_front_center_back']=np.rad2deg(x[27:]).tolist()
t['outer_angle']['actual_deg_note']='Legacy scalar is central initial value only; actual three values are case3d outer_angles_deg.'
t['angles']['independent_variables']=30
(R/'config/geometry_template.json').write_text(json.dumps(t,indent=2)+'\n',encoding='utf8')
spec['changed_physics']=['depth62; inner11.2x5+1.5x4; outer20 cubes3 per side+1mm gaps; outer three independent angles; one connected yoke with continuous triangulated gap connections']
spec['inherited_physics']=['ROI full xyz15x10x3mm at z36','lambda4.562227340614752e-5','All prior angle bounds, tolerances, material laws and hard constraints; inner five segments; new gaps explicitly specified in changed_physics and geometry_template']
(R/'config/experiment.json').write_text(json.dumps(spec,indent=2)+'\n',encoding='utf8')
for p in D.glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
assert read(R/'validation/geometry_mesh.json')['passed']
print('Driver AST, mesh gate and descriptive metadata passed; no field solves performed.')
