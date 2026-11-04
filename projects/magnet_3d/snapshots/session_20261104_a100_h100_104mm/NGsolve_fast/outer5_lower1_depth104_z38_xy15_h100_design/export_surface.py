"""Export the actual fused slit CAD boundary for scientific drawing; no field solve."""
import argparse,hashlib,json,sys
from collections import defaultdict
from pathlib import Path
import numpy as np
import ngsolve as ng
from netgen.occ import Pnt,OCCGeometry
p=argparse.ArgumentParser();p.add_argument('--initial',action='store_true');a=p.parse_args()
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v1';sys.path.insert(0,str(R/'code'))
from geometry3d import yoke_shape
from design3d import yoke_volume_mm3
ng.SetNumThreads(1)
label='initial' if a.initial else 'final';source=R/('config/case3d.json' if a.initial else 'results/endpoint_cold/case3d.json')
cfg=json.loads(source.read_text());steel=cfg['layout']['solids'][0];shape=yoke_shape(steel)
assert len(shape.solids)==1
with ng.TaskManager():
 mesh=ng.Mesh(OCCGeometry(shape).GenerateMesh(maxh=.004,grading=.35))
 assert abs(float(ng.Integrate(1,mesh))/(yoke_volume_mm3(steel)*1e-9)-1)<1e-7
vertices=np.array([v.point for v in mesh.vertices])*1000
faces=np.array([[v.nr for v in e.vertices] for e in mesh.Elements(ng.BND)])
assert faces.shape[1]==3
normals=np.cross(vertices[faces[:,1]]-vertices[faces[:,0]],vertices[faces[:,2]]-vertices[faces[:,0]])
normals/=np.linalg.norm(normals,axis=1)[:,None]
adj=defaultdict(list)
for i,tri in enumerate(faces):
 for u,v in zip(tri,np.roll(tri,-1)):adj[tuple(sorted((int(u),int(v))))].append(i)
assert all(len(q)==2 for q in adj.values())
edges=np.array([key for key,ids in adj.items() if abs(normals[ids[0]]@normals[ids[1]])<1-1e-8])
root=R/'validation/slit_geometry';root.mkdir(exist_ok=True)
target=root/(label+'_surface.npz');np.savez_compressed(target,vertices_mm=vertices,faces=faces,edges=edges)
mm=shape.Scale(Pnt(0,0,0),1000.)
assert abs(mm.mass/shape.mass/1e9-1)<1e-10
step=R/'output'/('yoke_'+label+'.step');mm.WriteStep(str(step))
metadata=dict(source=source.relative_to(R).as_posix(),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
 vertices=len(vertices),boundary_triangles=len(faces),physical_edges=len(edges),yoke_volume_mm3=mm.mass,
 vertices_units='mm',step_units='mm',new_field_solves=0,geometry_is_fused_actual_solid=True)
(root/(label+'_surface_metadata.json')).write_text(json.dumps(metadata,indent=2)+'\n')
print(json.dumps(metadata))
