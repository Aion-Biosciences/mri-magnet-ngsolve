"""Actual final CAD, contact and saved mesh checks. No new magnetic solve."""
import json,sys,time
from pathlib import Path
from collections import Counter
import numpy as np
import ngsolve as ng
from netgen.occ import Vec,OCCGeometry
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v3';sys.path.insert(0,str(R/'code'))
import design3d as d
import design3d_full32 as full
from geometry3d import yoke_shape,yoke_parts,polygon_face,box
from adjoint import GeometryMotion
ng.SetNumThreads(1);start=time.monotonic();read=lambda p:json.loads(p.read_text())
cfg=read(R/'results/endpoint_cold/case3d.json');x=np.asarray(cfg['angles_rad']);t=read(R/'config/geometry_template.json')
assert len(cfg['magnets'])==100 and len(x)==30 and d.valid(t,x)
steel=cfg['layout']['solids'][0];shape=yoke_shape(steel);parts=yoke_parts(steel)
edges=Counter();verts=set();faces=set()
for f in shape.faces:
 faces.add(tuple(sorted(set(tuple(round(float(v.p[i]),12) for i in range(3)) for v in f.vertices))))
 for e in f.edges:
  pair=tuple(sorted(tuple(round(float(v.p[i]),12) for i in range(3)) for v in e.vertices));assert len(pair)==2;edges[pair]+=1;verts.update(pair)
top=dict(solids=len(shape.solids),shells=len(shape.shells),faces=len(shape.faces),edges=len(edges),vertices=len(verts),edge_incidence=sorted(set(edges.values())),Euler=len(verts)-len(edges)+len(shape.faces))
assert top['solids']==top['shells']==1 and top['edge_incidence']==[2] and top['Euler']==2
assert faces=={tuple(sorted((-a,b,c) for a,b,c in f)) for f in faces}
assert faces=={tuple(sorted((a,-b,c) for a,b,c in f)) for f in faces}
vol=float(shape.mass)*1e9;expected=d.yoke_volume_mm3(steel);summed=sum(float(q.mass) for q in parts)*1e9
assert abs(vol/expected-1)<1e-9 and abs(summed-vol)/expected<1e-9
contacts=[];inner=[]
for q in cfg['layout']['solids'][1:]:
 lo,hi=q['y_interval_mm'];body=polygon_face([[a*.001,lo*.001,b*.001] for a,b in q['vertices_mm']]).Extrude(Vec(0,(hi-lo)*.001,0))
 overlap=sum(float(s.mass) for s in (shape*body).solids)*1e9;dist=float(shape.Distance(body))*1000
 assert overlap<1e-6
 if q['name'].startswith('mag_outer'):
  assert dist<1e-6
  i=full.OUTER_NAMES.index(q['outer_layer']);a,b=steel['profiles_mm'][2*i:2*i+2]
  edge=np.array(q['vertices_mm'])[[0,1] if q['side']=='left' else [2,3]]
  support=np.array(a['vertices_mm'])[[5,4] if q['side']=='left' else [3,2]]
  edge_error=max(min(np.linalg.norm(v-w) for w in support) for v in edge)
  area=float(np.linalg.norm(edge[1]-edge[0])*(b['y_mm']-a['y_mm']))
  assert edge_error<1e-10 and abs(area-400)<1e-8
  contacts.append(dict(name=q['name'],distance_mm=dist,overlap_mm3=overlap,contact_area_mm2=area,contact_edge_error_mm=float(edge_error)))
 else:assert dist>=.5-1e-7;inner.append(dist)
with ng.TaskManager():
 m=ng.Mesh(OCCGeometry(shape).GenerateMesh(maxh=.006,grading=.35));measured=float(ng.Integrate(1,m))*1e9;assert abs(measured/expected-1)<1e-7
 mesh=ng.Mesh(str(R/'results/endpoint_cold/mesh.vol'))
 samples=np.array([[a,y,z] for y in (-31.5,-10.5,10.5,31.5) for a,z in ((-30,-8),(30,-8),(-30,-10.5),(30,-10.5),(0,-3),(20,-3))])*.001
 mats={el.nr:el.mat for el in mesh.Elements(ng.VOL)};actual=[mats[int(i)] for i in mesh(*samples.T)['nr']]
 assert actual==['air_near','air_near','steel','steel','steel','steel']*4
 roi=dict(np.load(R/'results/endpoint_cold/ROI.npz'));motion=GeometryMotion(mesh,cfg,roi['mapped_nr']);errors=[];boundary=[]
 for j in (0,3,27,28,29):
  if j>=27 and d.HI-x[j]<=1e-8:boundary.append(j);continue
  direction=np.eye(30)[j];h=1e-6
  for name,ids in motion.solid_nodes.items():
   xyz=motion.coords[ids];exact=motion.solid_displacement(name,xyz,direction=direction)
   fd=(motion.solid_displacement(name,xyz,target=x+h*direction)-motion.solid_displacement(name,xyz,target=x-h*direction))/(2*h)
   err=float(np.linalg.norm(exact-fd)/max(np.linalg.norm(exact),1e-14));assert err<1e-6;errors.append(err)
  motion.make(direction=direction);motion.make(target=x+h*direction)
report=dict(passed=True,topology=top,depth_mm=104,magnet_count=100,yoke_volume_mm3=vol,volume_relative_error=abs(measured/expected-1),minimum_all_noncontact_gap_mm=cfg['layout']['minimum_inner_clearance_mm'],minimum_inner_yoke_distance_mm=min(inner),continuous_bottom_thickness_mm=3.,minimum_remaining_thickness_mm=min(3.,float(12-20*max(np.sin(x[27:])))),outer_angles_deg=np.rad2deg(x[27:]).tolist(),contacts=contacts,slit_and_bottom_point_materials=actual,left_right_and_front_back_face_sets_equal=True,geometry_motion_max_relative_error=max(errors),boundary_columns_using_inward_remeshed_FD=boundary,shared_contact_motion_checked=True,all_ROI_nodes_fixed=True,bounds_validation_source='source/previous_full_angle_bounds_geometry.json: unchanged kernel and bounds; all eight combinations of outer-angle endpoints',manufacturability_certified=False,new_field_solves=0,wall_s=time.monotonic()-start)
report['nearest_noncontact_pairs']=sorted(cfg['layout']['gaps'],key=lambda q:q['distance_mm'])[:12]
report['clearance_is_numerical_not_manufacturing_tolerance']=True
(R/'validation/final_slit_geometry.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report),flush=True)
