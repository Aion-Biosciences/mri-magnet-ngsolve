from pathlib import Path
import json,math,ast,datetime
R=Path(__file__).resolve().parent
c=json.loads((R/'config/initial_depth80.json').read_text())
inner=[]
for s in c['layout']['solids']:
 if not s['name'].startswith('mag_inner'):continue
 pts=s['vertices_mm'];cx=sum(p[0] for p in pts)/len(pts);cz=sum(p[1] for p in pts)/len(pts)
 radius=max(math.hypot(p[0]-cx,p[1]-cz) for p in pts)
 inner.append({'name':s['name'],'max_top_for_any_rotation_mm':cz+radius,'min_abs_x_for_any_rotation_mm':abs(cx)-radius})
assert max(r['max_top_for_any_rotation_mm'] for r in inner)<12
assert min(r['min_abs_x_for_any_rotation_mm'] for r in inner)>.25
assert 10*math.cos(math.radians(7))<12
for n in ['geometry3d.py','mesh_recovery_test.py']:ast.parse((R/'code'/n).read_text())
r={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'policy':'avoid_magnet_cuts_v1','physical_geometry_changed':False,
   'column_lower_z_mm':12,'axis_halfwidth_mm':.25,'inner_all_rotation_bounds':inner,
   'main_max_top_at_7deg_mm':10*math.cos(math.radians(7)),
   'rationale':'Air refinement interfaces previously crossed rotated magnets at low z. New column starts above all possible magnet tops, narrow axis stays between all possible inner polygons. Exact physical solids, remanence, BH, outer boundary and ROI fine-region mesh sizes remain unchanged. Near air subtracts both column and axis to avoid overlapping subdivisions.',
   'adoption_gate':'Cold initial agreement and difficult-point convergence; no assumption that faster is more accurate.'}
(R/'validation/air_partition_geometry.json').write_text(json.dumps(r,indent=2));print(json.dumps(r))
