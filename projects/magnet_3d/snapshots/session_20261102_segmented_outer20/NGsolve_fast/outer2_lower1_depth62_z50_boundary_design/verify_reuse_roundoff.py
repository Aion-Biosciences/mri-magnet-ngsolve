"""Rebuild derived Br vectors on each runtime; no FEM and no field/config edits."""
import json,math,os,platform,sys
from pathlib import Path
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer2_lower1_depth62_z50_20261102_v2'
sys.path.insert(0,str(R/'code'))
from design3d import build
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def local(s):
 return Path('C:/')/s.removeprefix('/mnt/c/') if os.name=='nt' else Path(s)
rows=[];deltas=[]
for item in read(R/'validation/field_reuse_provenance.json'):
 source=read(local(item['source'])/'config/case3d.json');destination=read(local(item['destination'])/'config/case3d.json')
 regenerated=build(read(R/'config/geometry_template.json'),source['angles_rad'])
 assert source['angles_rad']==destination['angles_rad']
 for key in ('layout','mur','steel','ROI','objective'):assert source[key]==destination[key],key
 for name,a in source['magnets'].items():
  b=destination['magnets'][name]
  assert set(a)==set(b) and {k:v for k,v in a.items() if k!='Br_xyz_T'}=={k:v for k,v in b.items() if k!='Br_xyz_T'}
  for component,(x,y) in enumerate(zip(a['Br_xyz_T'],b['Br_xyz_T'])):
   if x!=y:
    ulp=max(math.ulp(x),math.ulp(y));assert abs(x-y)<=ulp
    deltas.append(dict(case=local(item['destination']).name,magnet=name,component=component,source_T=x,destination_T=y,absolute_delta_T=abs(x-y),ULPs=abs(x-y)/ulp))
 rows.append(dict(case=local(item['destination']).name,regenerated_matches_source=regenerated['magnets']==source['magnets'],regenerated_matches_destination=regenerated['magnets']==destination['magnets']))
tag='windows' if os.name=='nt' else 'linux'
assert all(q['regenerated_matches_destination' if tag=='windows' else 'regenerated_matches_source'] for q in rows)
result=dict(passed=True,platform=platform.platform(),runtime=tag,cases=rows,differences=deltas,new_field_solves=0,
 maximum_absolute_delta_T=max(q['absolute_delta_T'] for q in deltas),maximum_ULPs=max(q['ULPs'] for q in deltas),
 interpretation='Same angles/material/geometry; platform math.cos produces one-ULP derived Br differences; numerical field and symmetry thresholds unchanged.')
(R/'validation'/('reused_Br_roundoff_'+tag+'.json')).write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
print(json.dumps(dict(passed=True,runtime=tag,cases=len(rows),changed_components=len(deltas),maximum_absolute_delta_T=result['maximum_absolute_delta_T'],new_field_solves=0)))
