import json,hashlib,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read_case():return json.loads((ROOT/'config/case.json').read_text())
def signed_area(p):return sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(p,p[1:]+p[:1]))/2
def rectangle(x,z,s):return [[x-s/2,z-s/2],[x+s/2,z-s/2],[x+s/2,z+s/2],[x-s/2,z+s/2]]
def validate_config(c):
 assert c['formulation']=='planar_2D_Ay_infinite_depth'
 g=c['geometry_mm'];assert g['inner_count']==18 and len(g['inner_centers_xz_mm'])==18
 assert g['main_width_mm']==g['main_height_mm']==20 and g['yoke_thickness_mm']==10
 assert c['ROI']['center_mm']==[0.,40.] and c['ROI']['width_mm']==15 and c['ROI']['thickness_mm']==3
 assert len(c['symmetry']['pairs'])==9 and c['per_case_constraints']['mean_field_lower_bound_T']==.06
 assert c['execution']['initial_solve_released'] and c['execution']['optimization_authorized']
def require_initial_solve_release(c):validate_config(c)
def layout(c,**kwargs):
 validate_config(c);g=c['geometry_mm'];names=['steel','mag_left','mag_right']+[f'mag_inner_{i}' for i in range(18)]
 p=[g['steel_polygon'],g['main_left_polygon'],g['main_right_polygon']]+[rectangle(x,z,s) for (x,z),s in zip(g['inner_centers_xz_mm'],g['inner_sizes_mm'])]
 assert all(signed_area(v)>0 for v in p);assert abs(signed_area(p[0])-700)<1e-8
 assert all(abs(signed_area(v)-400)<1e-8 for v in p[1:3])
 geometry=json.loads((ROOT/'preview/geometry_config.json').read_text(encoding='utf8'))
 expected=[next(m for m in geometry['solids'] if m['kind']=='steel')['vertices_mm']]+[m['vertices_mm'] for m in geometry['solids'] if m['kind']=='main']+[m['vertices_mm'] for m in geometry['solids'] if m['kind']=='inner']
 assert p==expected
 return {'solids':[{'domain':i+3,'name':n,'vertices_mm':v} for i,(n,v) in enumerate(zip(names,p))],'geometry_fixed':True}
def geometry_signature(c,**kwargs):return hashlib.sha256(json.dumps(layout(c)['solids'],sort_keys=True).encode()).hexdigest()
