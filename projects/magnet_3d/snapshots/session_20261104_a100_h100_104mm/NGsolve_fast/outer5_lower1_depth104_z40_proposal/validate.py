"""One-thread geometry-only proposal checks, actual CAD surface export; no fields."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import hashlib,itertools,json,math,sys,time
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
P=Path(__file__).resolve().parents[1];R=P/'runs/proposal_outer5_lower1_depth104_z40_20261103_v1'
sys.path.insert(0,str(R/'code'))
import design3d as d
import design3d_full32 as full
from roi_objective import roi_points
import ngsolve as ng
from netgen.occ import Vec,Pnt,OCCGeometry
from geometry3d import yoke_shape,yoke_parts,polygon_face,box
ng.SetNumThreads(1);start=time.perf_counter()
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
def emit(**v):print(json.dumps(v),flush=True)
t=read(R/'config/geometry_template.json');spec=read(R/'config/experiment.json');x=np.array(spec['initial_x_rad'])
c=d.build(t,x);assert len(c['magnets'])==100 and len(x)==30 and d.valid(t,x)
assert c['depth_mm']==104 and c['ROI']['center_xyz_mm']==[0,0,40] and c['ROI']['full_dimensions_xyz_mm']==[15,10,3]
assert c['objective']['gradient_weight']==4.562227340614752e-5 and not spec['optimization_authorized']
write(R/'config/case3d.json',c)
q,w=roi_points(c);assert np.max(np.sum(((q-[0,0,40])/[7.5,5,1.5])**2,axis=1))<1+1e-12
assert np.linalg.norm(np.average(q,axis=0,weights=w)-[0,0,40])<1e-9
direction=np.random.default_rng(10430).normal(size=30);direction/=np.linalg.norm(direction);h=2e-6
jac=d.constraint_jac(t,x);fd=(d.constraints(t,x+h*direction)-d.constraints(t,x-h*direction))/(2*h)
jerr=float(np.linalg.norm(jac@direction-fd)/max(np.linalg.norm(fd),1e-14));assert jerr<1e-5
probes=np.array([[a,y,z] for a in (-35,-20,0,20,35) for y in (-42,-31.5,-21,-10.5,0,10.5,21,31.5,42) for z in (-11,-10)])*.001
motion=[]
for k,ids in [(27,[27,31]),(28,[28,30]),(29,[29])]:
 actual=d.slit_steel_displacement(x,probes,direction=np.eye(30)[k]);parts=sum(full.slit_steel_displacement(d.expand(x),probes,direction=np.eye(32)[i]) for i in ids)
 delta=(d.slit_steel_displacement(x,probes,target=x+h*np.eye(30)[k])-d.slit_steel_displacement(x,probes,target=x-h*np.eye(30)[k]))/(2*h)
 err=float(np.linalg.norm(delta-actual)/np.linalg.norm(actual));sumerr=float(np.max(abs(parts-actual)));assert err<1e-6 and sumerr<1e-15
 motion.append(dict(variable=k,physical_columns=ids,FD_relative_error=err,shared_sum_error_m=sumerr))
def topology(shape):
 edges=Counter();verts=set()
 for f in shape.faces:
  for e in f.edges:
   pair=tuple(sorted(tuple(round(float(v.p[i]),12) for i in range(3)) for v in e.vertices));assert len(pair)==2
   edges[pair]+=1;verts.update(pair)
 out=dict(solids=len(shape.solids),shells=len(shape.shells),faces=len(shape.faces),edges=len(edges),vertices=len(verts),edge_incidence=sorted(set(edges.values())),Euler=len(verts)-len(edges)+len(shape.faces))
 assert out['solids']==out['shells']==1 and out['edge_incidence']==[2] and out['Euler']==2,out
 for name,sign in [('left_right',[-1,1,1]),('front_back',[1,-1,1])]:
  err=max(min(np.linalg.norm(np.array(v)*sign-np.array(w)) for w in verts) for v in verts)*1000;assert err<1e-7
  out[name+'_mirror_error_mm']=float(err)
 return out
def prism(q):
 lo,hi=q['y_interval_mm'];return polygon_face([[a*.001,lo*.001,b*.001] for a,b in q['vertices_mm']]).Extrude(Vec(0,(hi-lo)*.001,0))
def mass(shape):return sum(float(s.mass) for s in shape.solids)
cases=[('initial',x[27:].tolist())]+[('bounds_'+''.join(str(i) for i in bits),[d.LO if i==0 else d.HI for i in bits]) for bits in itertools.product((0,1),repeat=3)]
rows=[];initial_shape=None
for label,angles in cases:
 xx=x.copy();xx[27:]=angles;solids,_,_=d.geometry(t,xx);steel=solids[0];shape=yoke_shape(steel);top=topology(shape)
 expected=d.yoke_volume_mm3(steel);vol=float(shape.mass)*1e9;parts=sum(float(p.mass) for p in yoke_parts(steel))*1e9
 assert abs(vol/expected-1)<1e-9 and abs(parts-vol)/expected<1e-9
 contacts=[]
 for mag in solids[1:11]:
  i=full.OUTER_NAMES.index(mag['outer_layer']);a,b=steel['profiles_mm'][2*i:2*i+2]
  edge=np.array(mag['vertices_mm'])[[0,1] if mag['side']=='left' else [2,3]];support=np.array(a['vertices_mm'])[[5,4] if mag['side']=='left' else [3,2]]
  err=max(min(np.linalg.norm(v-w) for w in support) for v in edge);area=np.linalg.norm(edge[1]-edge[0])*(b['y_mm']-a['y_mm'])
  assert err<1e-10 and abs(area-400)<1e-8
  body=prism(mag);overlap=mass(shape*body)*1e9;distance=float(shape.Distance(body))*1000
  assert overlap<1e-6 and distance<1e-6
  contacts.append(dict(magnet=mag['name'],edge_error_mm=float(err),area_mm2=float(area),overlap_mm3=overlap,distance_mm=distance))
 for lo,hi in full.SLIT_INTERVALS:
  y=(lo+hi)/2
  for a in (-30,30):
   air=box([a-.1,y-.1,-8.1,a+.1,y+.1,-7.9]);bottom=box([a-.1,y-.1,-10.6,a+.1,y+.1,-10.4])
   assert mass(shape*air)<1e-15 and abs(mass(shape*bottom)/bottom.mass-1)<1e-8
  center=box([-.1,y-.1,-3.1,.1,y+.1,-2.9]);assert abs(mass(shape*center)/center.mass-1)<1e-8
 row=dict(case=label,topology=top,outer_reduced_deg=np.rad2deg(angles).tolist(),volume_mm3=vol,volume_relative_error=abs(vol/expected-1),contacts=contacts,slits_air_and_base_central_steel=True,minimum_residual_yoke_mm=float(min(12-20*np.sin(angles))),geometry_constraints_min_mm=float(d.constraints(t,xx).min()))
 assert row['minimum_residual_yoke_mm']>=3-1e-10
 if label=='initial':
  initial_shape=shape;inner=[]
  for mag in solids[11:]:
   body=prism(mag);dist=float(shape.Distance(body))*1000;overlap=mass(shape*body)*1e9;assert dist>=.5-1e-7 and overlap<1e-6;inner.append(dist)
  row['minimum_actual_inner_yoke_distance_mm']=min(inner)
 rows.append(row);emit(stage='CAD_checked',case=label,one_closed_solid=True)
# Only a small isolated-yoke mesh for the actual boundary drawing, no air mesh or field.
with ng.TaskManager():
 mesh=ng.Mesh(OCCGeometry(initial_shape).GenerateMesh(maxh=.006,grading=.35))
 measured=float(ng.Integrate(1,mesh))*1e9
assert abs(measured/rows[0]['volume_mm3']-1)<1e-7
vertices=np.array([v.point for v in mesh.vertices])*1000;faces=np.array([[v.nr for v in e.vertices] for e in mesh.Elements(ng.BND)])
normals=np.cross(vertices[faces[:,1]]-vertices[faces[:,0]],vertices[faces[:,2]]-vertices[faces[:,0]]);normals/=np.linalg.norm(normals,axis=1)[:,None]
adj=defaultdict(list)
for i,tri in enumerate(faces):
 for u,v in zip(tri,np.roll(tri,-1)):adj[tuple(sorted((int(u),int(v))))].append(i)
assert all(len(q)==2 for q in adj.values());edges=np.array([key for key,ids in adj.items() if abs(normals[ids[0]]@normals[ids[1]])<1-1e-8])
np.savez_compressed(R/'validation/initial_surface.npz',vertices_mm=vertices,faces=faces,edges=edges)
initial_shape.Scale(Pnt(0,0,0),1000).WriteStep(str(R/'output/yoke_proposal_mm.step'))
summary=dict(passed=True,scope='Geometry-only proposal; no full air mesh, field or adjoint validation yet',magnets=100,inner=90,outer=10,variables=30,depth_mm=104,
 initial_minimum_magnet_gap_mm=min(v['distance_mm'] for v in c['layout']['gaps'] if v['exact']),initial_minimum_all_noncontact_certificate_mm=c['layout']['minimum_inner_clearance_mm'],
 all_angles_lower_row_yoke_clearance_certificate_mm=4.5-2.5*math.sqrt(2),constraint_Jacobian_relative_error=jerr,shared_steel_motion=motion,
 actual_CAD_cases=rows,isolated_yoke_surface_triangles=len(faces),yoke_mesh_volume_relative_error=abs(measured/rows[0]['volume_mm3']-1),new_field_solves=0,optimization_started=False,manufacturability_certified=False,elapsed_s=time.perf_counter()-start)
write(R/'validation/geometry_proposal.json',summary)
for f,h in read(R/'validation/source_before.json').items():assert hashlib.sha256((P/f).read_bytes()).hexdigest()==h
write(R/'validation/source_unchanged.json',dict(passed=True,files=len(read(R/'validation/source_before.json'))))
emit(stage='geometry_proposal_passed',min_gap_mm=summary['initial_minimum_all_noncontact_certificate_mm'],elapsed_s=summary['elapsed_s'],new_field_solves=0)
