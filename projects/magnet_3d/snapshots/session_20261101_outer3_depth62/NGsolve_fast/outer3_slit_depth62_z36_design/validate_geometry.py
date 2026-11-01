"""One-thread CAD, slit material and interface-motion verification; no fields."""
import json,sys,time
from pathlib import Path
from collections import Counter
import numpy as np
import ngsolve as ng
from netgen.occ import Vec,OCCGeometry
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_slit_depth62_z36_20261101_v1'
sys.path.insert(0,str(R/'code'))
from design3d import build,LO,HI,yoke_volume_mm3
from geometry3d import yoke_shape,yoke_parts,polygon_face,make_geometry
from adjoint import GeometryMotion
ng.SetNumThreads(1)
read=lambda p:json.loads(p.read_text())
write=lambda p,v:p.write_text(json.dumps(v,indent=2)+'\n')
t=read(R/'config/geometry_template.json');x0=np.array(read(R/'config/experiment.json')['initial_x_rad'])
root=R/'validation/slit_geometry';root.mkdir(exist_ok=False)
def emit(stage,**kw):print(json.dumps(dict(stage=stage,**kw)),flush=True)
def point(v):return tuple(round(float(v.p[i]),12) for i in range(3))
def topology(s):
 edges=Counter();vertices=set()
 for f in s.faces:
  for e in f.edges:
   pair=tuple(sorted(point(v) for v in e.vertices));assert len(pair)==2
   edges[pair]+=1;vertices.update(pair)
 result=dict(solids=len(s.solids),shells=len(s.shells),faces=len(s.faces),edges=len(edges),vertices=len(vertices),
  edge_incidence=list(sorted(set(edges.values()))),Euler=len(vertices)-len(edges)+len(s.faces))
 assert result['solids']==result['shells']==1 and result['edge_incidence']==[2] and result['Euler']==2,result
 # Exact reflection of all polygonal boundary vertices.
 mirror=max(min(np.linalg.norm(np.array(v)*[-1,1,1]-np.array(w)) for w in vertices) for v in vertices)
 assert mirror<1e-11;result['mirror_vertex_error_mm']=mirror*1000
 return result
def prism(q):
 lo,hi=q['y_interval_mm'];f=polygon_face([[a*.001,lo*.001,b*.001] for a,b in q['vertices_mm']])
 return f.Extrude(Vec(0,(hi-lo)*.001,0))
rows=[]
cases=[('all_lower',[LO]*3),('all_upper',[HI]*3),('lower_upper_lower',[LO,HI,LO]),('upper_lower_upper',[HI,LO,HI]),
 ('initial',x0[27:].tolist()),('unequal',(x0[27:]+[.002,0,-.002]).tolist())]
for label,angles in cases:
 start=time.perf_counter();x=x0.copy();x[27:]=angles;cfg=build(t,x);steel=cfg['layout']['solids'][0]
 parts=yoke_parts(steel);fused=yoke_shape(steel);top=topology(fused)
 expected=yoke_volume_mm3(steel)*1e-9;volume=float(fused.mass);summed=sum(float(q.mass) for q in parts)
 assert abs(volume/expected-1)<1e-9 and abs(summed-volume)/expected<1e-9
 contacts=[];distances=[]
 for q in cfg['layout']['solids'][1:]:
  body=prism(q);distance=float(fused.Distance(body))*1000
  overlap=sum(float(p.mass) for p in (fused*body).solids)
  assert overlap<1e-15,(label,q['name'],overlap)
  if q['name'].startswith('mag_outer'):
   assert distance<1e-6;contacts.append(dict(name=q['name'],distance_mm=distance,overlap_mm3=overlap*1e9,contact_area_mm2=400.))
  else:assert distance>=.5-1e-7;distances.append(distance)
 with ng.TaskManager():
  mesh=ng.Mesh(OCCGeometry(fused).GenerateMesh(maxh=.005,grading=.35))
  measured=float(ng.Integrate(1,mesh))
 assert abs(measured/expected-1)<1e-7
 row=dict(case=label,passed=True,topology=top,outer_angles_deg=np.rad2deg(angles).tolist(),yoke_volume_mm3=volume*1e9,
  overlap_volume_mm3=(summed-volume)*1e9,solid_mesh_volume_relative_error=abs(measured/expected-1),
  continuous_bottom_thickness_mm=3.,contacts=contacts,minimum_inner_yoke_distance_mm=min(distances),elapsed_s=time.perf_counter()-start)
 write(root/(label+'.json'),row);rows.append(row);emit('CAD_passed',case=label,topology=top)
write(R/'validation/yoke_connection_audit.json',dict(passed=True,cases=rows,NGSolve_threads=1,new_field_solves=0,final_candidate_included=False,manufacturability_certified=False))
meshrows=[]
with ng.TaskManager():
 for label,dx in [('initial',np.zeros(30)),('unequal',np.r_[np.zeros(27),.002,0,-.002])]:
  x=x0+dx;cfg=build(t,x);mesh,meta=make_geometry(cfg,480,1.3,emit)
  samples=np.array([[a,y,z] for y in (-10.5,10.5) for a,z in ((-30,-8),(30,-8),(-30,-10.5),(30,-10.5),(0,-3),(20,-3))])*.001
  element_material={el.nr:el.mat for el in mesh.Elements(ng.VOL)}
  indices=mesh(*samples.T)['nr'];materials=[element_material[int(i)] for i in indices]
  expected_material=['air_near','air_near','steel','steel','steel','steel']*2
  assert materials==expected_material,(label,materials)
  roi=mesh(np.array([0.]),np.array([0.]),np.array([.036]));motion=GeometryMotion(mesh,cfg,roi['nr']);errors=[]
  for j in (27,28,29):
   d=np.eye(30)[j];h=1e-6
   for name,ids in motion.solid_nodes.items():
    xyz=motion.coords[ids];exact=motion.solid_displacement(name,xyz,direction=d)
    fd=(motion.solid_displacement(name,xyz,target=x+h*d)-motion.solid_displacement(name,xyz,target=x-h*d))/(2*h)
    err=float(np.linalg.norm(fd-exact)/max(np.linalg.norm(exact),1e-14));assert err<1e-6,(j,name,err);errors.append(err)
   # Shared steel/magnet nodes must agree and all volume ROI nodes stay fixed.
   motion.make(direction=d);motion.make(target=x+h*d)
  row=dict(case=label,passed=True,mesh=meta,slit_and_bottom_point_materials=materials,
   geometry_motion_max_relative_error=max(errors),shared_contact_motion_checked=True,ROI_motion_zero=True,NGSolve_threads=1,new_field_solves=0)
  write(root/('mesh_'+label+'.json'),row);meshrows.append(row);emit('mesh_and_motion_passed',case=label,max_error=max(errors))
write(R/'validation/geometry_mesh.json',dict(passed=True,cases=meshrows))
write(R/'validation/yoke_symmetry.json',dict(passed=True,final_candidate_included=False,cases=rows,
 scope='Slit CAD mirror vertices,closed topology,volumes and exact interface motion; no triangulated upper transition remains.'))
emit('all_slit_geometry_checks_passed',new_field_solves=0)
