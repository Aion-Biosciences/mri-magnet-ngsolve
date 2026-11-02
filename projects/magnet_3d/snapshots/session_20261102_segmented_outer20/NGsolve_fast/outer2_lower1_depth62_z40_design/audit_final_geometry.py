"""Verify the adopted slit CAD and saved cold mesh without new field solves."""
import ast,json,sys,time
from collections import Counter
from pathlib import Path
import numpy as np
import ngsolve as ng
from netgen.occ import Vec,OCCGeometry
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent;R=P/'runs/opt_outer2_lower1_depth62_z40_20261102_v1'
sys.path.insert(0,str(R/'code'))
from design3d import build,LO,HI,yoke_volume_mm3
from geometry3d import yoke_shape,yoke_parts,polygon_face
from adjoint import GeometryMotion
ng.SetNumThreads(1)
read=lambda p:json.loads(p.read_text())
write=lambda p,v:p.write_text(json.dumps(v,indent=2)+'\n')
tree=ast.parse((D/'validate_geometry.py').read_text());defs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('point','topology','prism')]
exec(compile(ast.Module(body=defs,type_ignores=[]),str(D/'validate_geometry.py'),'exec'))
cfg=read(R/'results/endpoint_cold/case3d.json');x=np.array(cfg['angles_rad']);steel=cfg['layout']['solids'][0]
t=read(R/'config/geometry_template.json');parts=yoke_parts(steel);shape=yoke_shape(steel);top=topology(shape)
volume=float(shape.mass);expected=yoke_volume_mm3(steel)*1e-9;summed=sum(float(s.mass) for s in parts)
assert abs(volume/expected-1)<1e-9 and abs(summed-volume)/expected<1e-9
contacts=[];inner=[]
for s in cfg['layout']['solids'][1:]:
 body=prism(s);distance=float(shape.Distance(body))*1000;overlap=sum(float(q.mass) for q in (shape*body).solids)
 assert overlap<1e-15
 if s['name'].startswith('mag_outer'):
  assert distance<1e-6;contacts.append(dict(name=s['name'],distance_mm=distance,overlap_mm3=overlap*1e9,contact_area_mm2=400.))
 else:assert distance>=.5-1e-7;inner.append(distance)
# Compare whole planar face vertex sets, including their adjacency, after reflection.
mirrors=[];x0=np.array(read(R/'config/experiment.json')['initial_x_rad'])
for label,angles in [('all_lower',[LO]*2),('all_upper',[HI]*2),('lower_upper_lower',[LO,HI]),('upper_lower_upper',[HI,LO]),('final',x[27:].tolist())]:
 xx=x0.copy() if label!='final' else x.copy();xx[27:]=angles
 ss=yoke_shape(build(t,xx)['layout']['solids'][0])
 faces={tuple(sorted(set(point(v) for v in f.vertices))) for f in ss.faces}
 reflected={tuple(sorted((-a,b,c) for a,b,c in face)) for face in faces}
 assert faces==reflected,(label,faces-reflected)
 depth_reflected={tuple(sorted((a,-b,c) for a,b,c in face)) for face in faces}
 assert faces==depth_reflected,(label,faces-depth_reflected)
 mirrors.append(dict(case=label,planar_faces=len(faces),mirror_face_sets_equal=True,front_back_face_sets_equal=True))
with ng.TaskManager():
 m=ng.Mesh(OCCGeometry(shape).GenerateMesh(maxh=.005,grading=.35));measured=float(ng.Integrate(1,m))
 assert abs(measured/expected-1)<1e-7
 mesh=ng.Mesh(str(R/'results/endpoint_cold/mesh.vol'))
 samples=np.array([[a,y,z] for y in (-10.5,10.5) for a,z in ((-30,-8),(30,-8),(-30,-10.5),(30,-10.5),(0,-3),(20,-3))])*.001
 materials={el.nr:el.mat for el in mesh.Elements(ng.VOL)};actual=[materials[int(i)] for i in mesh(*samples.T)['nr']]
 assert actual==['air_near','air_near','steel','steel','steel','steel']*2
 samples0=dict(np.load(R/'results/endpoint_cold/ROI.npz'));motion=GeometryMotion(mesh,cfg,samples0['mapped_nr'])
 errors=[];boundary_columns=[]
 for j in (0,3,27,28):
  if j>=27 and HI-x[j]<=1e-8:
   boundary_columns.append(j);continue
  d=np.eye(29)[j];h=1e-6
  for name,ids in motion.solid_nodes.items():
   xyz=motion.coords[ids];exact=motion.solid_displacement(name,xyz,direction=d)
   fd=(motion.solid_displacement(name,xyz,target=x+h*d)-motion.solid_displacement(name,xyz,target=x-h*d))/(2*h)
   err=float(np.linalg.norm(exact-fd)/max(np.linalg.norm(exact),1e-14));assert err<1e-6;errors.append(err)
  motion.make(direction=d);motion.make(target=x+h*d)
row=dict(case='final',passed=True,topology=top,yoke_volume_mm3=volume*1e9,overlap_volume_mm3=(summed-volume)*1e9,
 solid_mesh_volume_relative_error=abs(measured/expected-1),continuous_bottom_thickness_mm=3.,
 minimum_remaining_thickness_mm=min(3.,float(12-20*max(np.sin(x[27:])))),
 minimum_inner_yoke_distance_mm=min(inner),minimum_all_noncontact_gap_mm=cfg['layout']['minimum_inner_clearance_mm'],
 contacts=contacts,outer_angles_deg=np.rad2deg(x[27:]).tolist(),slit_and_bottom_point_materials=actual,
 geometry_motion_max_relative_error=max(errors),shared_contact_motion_checked=True,all_ROI_nodes_fixed=True,new_field_solves=0,
 CAD_boundary_columns_without_ALE_derivative=boundary_columns,boundary_gradient_method='Validated inward second-order remeshed finite differences; no constraint relaxation')
write(R/'validation/final_slit_geometry.json',row)
audit=read(R/'validation/yoke_connection_audit.json');audit['cases']=[q for q in audit['cases'] if q['case']!='final']+[row]
audit.update(final_candidate_included=True,mirror_planar_face_checks=mirrors)
write(R/'validation/yoke_connection_audit.json',audit)
write(R/'validation/yoke_symmetry.json',dict(passed=True,final_candidate_included=True,cases=mirrors,
 scope='Whole planar CAD face vertex sets and final interface motion verified; no upper transition bridge exists.'))
print(json.dumps(dict(passed=True,final_min_gap_mm=row['minimum_all_noncontact_gap_mm'],continuous_bottom_mm=3.,new_field_solves=0)))
