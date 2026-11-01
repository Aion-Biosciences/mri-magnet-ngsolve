"""One-thread CAD/topology/contact audit after numerical jobs finish; no field solves."""
import json,sys,time
from pathlib import Path
from collections import Counter
import numpy as np
import ngsolve as ng
from netgen.occ import Vec,Pnt,OCCGeometry
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_depth62_z36_20261101_v2'
sys.path.insert(0,str(R/'code'))
from design3d import build,LO,HI,yoke_volume_mm3
from geometry3d import yoke_shape,polygon_face
ng.SetNumThreads(1)
read=lambda p:json.loads(p.read_text())
t=read(R/'config/geometry_template.json');x0=np.array(read(R/'config/experiment.json')['initial_x_rad'])
best=np.array(read(R/'results/selected_candidate.json')['angles_rad'])
root=R/'validation/yoke_connection';root.mkdir(exist_ok=False)

def pointkey(v):return tuple(round(float(v.p[i]),12) for i in range(3))
def topology(s):
 edges=Counter();vertices=set()
 for f in s.faces:
  for e in f.edges:
   pts=tuple(sorted(pointkey(v) for v in e.vertices));assert len(pts)==2
   edges[pts]+=1;vertices.update(pts)
 out=dict(solids=len(s.solids),shells=len(s.shells),faces=len(s.faces),unique_edges=len(edges),
          unique_vertices=len(vertices),edge_incidence_min=min(edges.values()),edge_incidence_max=max(edges.values()),
          Euler_characteristic=len(vertices)-len(edges)+len(s.faces))
 assert out['solids']==1 and out['shells']==1 and set(edges.values())=={2} and out['Euler_characteristic']==2,out
 return out

def prism(q):
 lo,hi=q['y_interval_mm'];f=polygon_face([[a*.001,lo*.001,b*.001] for a,b in q['vertices_mm']])
 return f.Extrude(Vec(0,(hi-lo)*.001,0))

rows=[]
cases=[('all_lower',[LO]*3),('all_upper',[HI]*3),('lower_upper_lower',[LO,HI,LO]),('upper_lower_upper',[HI,LO,HI]),('final',best[27:].tolist())]
for label,angles in cases:
 start=time.perf_counter();x=best.copy() if label=='final' else x0.copy();x[27:]=angles
 cfg=build(t,x);steel=cfg['layout']['solids'][0];partition=yoke_shape(steel);pieces=list(partition.solids)
 fused=pieces[0]
 for piece in pieces[1:]:fused=fused+piece
 top=topology(fused)
 expected=yoke_volume_mm3(steel)*1e-9;piece_volume=sum(s.mass for s in pieces);volume=float(fused.mass)
 assert abs(volume/expected-1)<1e-9 and abs(piece_volume-volume)/expected<1e-9
 contacts=[];distances=[]
 for q in cfg['layout']['solids'][1:]:
  body=prism(q);distance=float(fused.Distance(body))*1000
  if q['name'].startswith('mag_outer'):
   common=fused*body;overlap=sum(float(s.mass) for s in common.solids)
   assert overlap<1e-15 and distance<1e-6,(label,q['name'],overlap,distance)
   # The entire 20x20 contact rectangle is the local yoke chamfer.
   layer=('front','center','back').index(q['outer_layer']);poly=np.array(steel['profiles_mm'][2*layer]['vertices_mm'])
   edge=np.array(q['vertices_mm'])[[0,1] if q['side']=='left' else [2,3]]
   target=poly[[5,4] if q['side']=='left' else [3,2]]
   assert max(min(np.linalg.norm(v-w) for w in target) for v in edge)<1e-10
   contacts.append(dict(magnet=q['name'],distance_mm=distance,intersection_volume_mm3=overlap*1e9,analytic_contact_area_mm2=400.))
  else:
   assert distance>=.5-1e-7,(label,q['name'],distance);distances.append(distance)
 fused.mat('steel')
 with ng.TaskManager():
  mesh=ng.Mesh(OCCGeometry(fused).GenerateMesh(maxh=.005,grading=.35))
  measured=float(ng.Integrate(1,mesh))
 assert abs(measured/expected-1)<1e-7
 remaining=12-20*max(np.sin(angles));assert remaining>=3-1e-12
 row=dict(case=label,outer_angles_deg=np.rad2deg(angles).tolist(),passed=True,topology=top,
          computational_subsolids=len(pieces),piece_volume_mm3=piece_volume*1e9,fused_volume_mm3=volume*1e9,
          sum_minus_union_volume_mm3=(piece_volume-volume)*1e9,relative_volume_error=abs(volume/expected-1),
          closed_solid_mesh_volume_relative_error=abs(measured/expected-1),minimum_remaining_thickness_mm=float(remaining),
          minimum_inner_yoke_distance_mm=min(distances),contacts=contacts,
          minimum_all_noncontact_gap_mm=cfg['layout']['minimum_inner_clearance_mm'],elapsed_s=time.perf_counter()-start)
 (root/(label+'.json')).write_text(json.dumps(row,indent=2)+'\n');rows.append(row)
 if label=='final':
  mm=fused.Scale(Pnt(0,0,0),1000.)
  assert abs(mm.mass/fused.mass/1e9-1)<1e-10
  mm.WriteStep(str(R/'output/yoke_final.step'));fused.WriteBrep(str(root/'yoke_final.brep'))
 print(json.dumps(dict(case=label,passed=True,topology=top,minimum_remaining_thickness_mm=float(remaining))),flush=True)
out=dict(passed=True,cases=rows,NGSolve_threads=1,new_field_solves=0,
         construction='One fused CAD solid; FEM retains conforming computational steel subregions with no physical material gap.',
         checks='Connected single solid and shell,closed boundary edge incidence,Euler2,positive exact volume,union versus summed volume,no outer intersection,all inner distances,contact geometry,independent solid-only meshing,remaining thickness.',
         numerical_geometry_only=True,manufacturability_certified=False,
         manufacturing_unverified=['Tool radius and access','Sharp internal corners and required fillets','Machining/assembly tolerances','Adhesive and coating thickness','Mechanical strength and steel material characterization'])
(R/'validation/yoke_connection_audit.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(dict(all_connection_checks_passed=True,cases=len(rows),new_field_solves=0)))
