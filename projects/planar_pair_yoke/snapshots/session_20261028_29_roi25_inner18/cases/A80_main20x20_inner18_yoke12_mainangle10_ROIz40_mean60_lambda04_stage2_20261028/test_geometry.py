from pathlib import Path
import json,sys,math,hashlib
import numpy as np
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
from outer_geometry import derive,physical,constraints,LO,HI
from case_spec import layout,signed_area,clip_convex
c=json.loads((R/'config/case.json').read_text());source=json.loads((Path(c['initialization']['source_case'])/'config/case.json').read_text())
ang=c['angles']['initial_deg_left_to_right'];rows=[]
for a in [math.degrees(LO),15.,math.degrees(HI)]:
 q=derive(c,a,ang,False);g=q['geometry_mm'];ps=[g['main_left_polygon'],g['main_right_polygon']]
 assert all(abs(signed_area(p)-400)<1e-10 for p in ps)
 assert max(abs(signed_area(clip_convex(p,g['steel_polygon']))) for p in ps)<1e-10
 width=max(p[0] for poly in ps for p in poly)-min(p[0] for poly in ps for p in poly)
 assert abs(width-(80+40*math.sin(math.radians(a))))<1e-10
 assert np.max(abs(np.array(ps[0])+np.array([[-x,z] for x,z in ps[1][::-1]])*-1))<1e-10
 from case_spec import gap_records
 mingap=min(gap_records(q,ang),key=lambda r:r['distance_mm'])
 rows.append({'alpha_deg':a,'whole_width_mm':width,'remaining_thickness_mm':q['geometry_guard']['outer_remaining_thickness_mm'],'minimum_gap':mingap})
q=derive(c,15.,ang);g=q['geometry_mm']
assert np.max(abs(np.array(g['main_left_polygon'])-np.array(source['geometry_mm']['main_left_polygon'])))<1e-12
assert np.max(abs(np.array(g['steel_polygon'])[2:]-np.array(source['geometry_mm']['steel_polygon'])[2:]))<1e-12
assert abs(g['steel_total_area_mm2']-source['geometry_mm']['steel_total_area_mm2']-160)<1e-10
(R/'config/case.json').write_text(json.dumps(q,indent=2),encoding='utf8')
out={'passed':True,'main15_and_upper_yoke_surface_match_source':True,'only_bottom_lowered2mm_at_initial_angle':True,'main20x20_area_checked':True,'intentional_main_yoke_contact_no_overlap':True,'tests':rows,'current_initial_min_gap_mm':layout(q,ang)['minimum_inner_clearance_mm'],'all_rotation_collision_free_claimed':False,'candidate_polygon_constraints_required':True}
(R/'validation/geometry_tests.json').write_text(json.dumps(out,indent=2))
print(json.dumps(out))
