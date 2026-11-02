"""Analytic full-contact rectangle verification, independent of zero-distance CAD tests."""
import json,sys
from pathlib import Path
import numpy as np
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_slit_depth62_z32_20261102_v1';sys.path.insert(0,str(R/'code'))
from design3d import build,LO,HI
read=lambda p:json.loads(p.read_text())
t=read(R/'config/geometry_template.json');x0=np.array(read(R/'config/experiment.json')['initial_x_rad'])
xf=np.array(read(R/'results/selected_candidate.json')['angles_rad']);rows=[]
for label,angles in [('initial',x0[27:]),('lower',[LO]*3),('upper',[HI]*3),('lower_upper_lower',[LO,HI,LO]),('upper_lower_upper',[HI,LO,HI]),('final',xf[27:])]:
 x=xf.copy() if label=='final' else x0.copy();x[27:]=angles;c=build(t,x);steel=c['layout']['solids'][0];contacts=[]
 for q in c['layout']['solids'][1:7]:
  layer=('front','center','back').index(q['outer_layer']);a,b=steel['profiles_mm'][2*layer:2*layer+2]
  assert q['y_interval_mm']==[a['y_mm'],b['y_mm']] and a['vertices_mm']==b['vertices_mm']
  edge=np.array(q['vertices_mm'])[[0,1] if q['side']=='left' else [2,3]]
  support=np.array(a['vertices_mm'])[[5,4] if q['side']=='left' else [3,2]]
  error=max(min(np.linalg.norm(v-w) for w in support) for v in edge);assert error<1e-10
  length=np.linalg.norm(edge[1]-edge[0]);depth=b['y_mm']-a['y_mm'];area=length*depth
  assert abs(length-20)<1e-10 and depth==20 and abs(area-400)<1e-8
  assert all(min(b['y_mm'],hi)-max(a['y_mm'],lo)<=0 for lo,hi in steel['slit_y_intervals_mm'])
  contacts.append(dict(magnet=q['name'],edge_matching_error_mm=float(error),contact_edge_length_mm=float(length),
    depth_mm=depth,area_mm2=float(area),slit_overlaps_positive_contact_area=False))
 rows.append(dict(case=label,contacts=contacts,passed=True))
out=dict(passed=True,cases=rows,new_field_solves=0,method='Full rectangle spans exactly the matching constant-yoke chamfer edge and same 20mm y interval; slit intervals intersect only zero-area endpoint edges.')
(R/'validation/contact_face_geometry.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(dict(passed=True,cases=len(rows),contact_rectangles=sum(len(r['contacts']) for r in rows))))
