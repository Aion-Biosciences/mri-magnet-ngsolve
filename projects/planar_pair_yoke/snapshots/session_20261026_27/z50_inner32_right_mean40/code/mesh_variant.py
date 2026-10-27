import json,time,hashlib,os
from pathlib import Path
import ngsolve as ng
from case_spec import read_case,layout
from solve_initial import geometry
R=Path(__file__).resolve().parents[1]
def main(label):
 started=time.perf_counter();c=read_case();plan=layout(c)
 folder,h,L={'base':('base',.65,.96),'refined':('mesh_refined',.5,.96),'expanded':('boundary_expanded',.65,1.92)}[label]
 path=R/'inputs/source_run/meshes'/folder;path.mkdir(parents=True,exist_ok=False)
 mesh,areas=geometry(c,plan,L,h);mesh.ngmesh.Save(str(path/'mesh.vol'))
 assert len(mesh.GetMaterials())==38 and all('mag_inner_'+str(i) in mesh.GetMaterials() for i in range(32))
 removed=[]
 for x,z in [(-125/6,16.5),(125/6,16.5)]+[(x,25.5) for x in [-125/6,-49/3,-11.75,-43/6,43/6,11.75,49/3,125/6]]:
  mp=mesh(x*.001,z*.001);mat=mesh[ng.ElementId(ng.VOL,mp.nr)].mat
  assert mat=='air_near',(x,z,mat);removed.append(dict(center_mm=[x,z],material=mat))
 fes=ng.H1(mesh,order=3,dirichlet='outer')
 data=dict(mesh_s=time.perf_counter()-started,areas=areas,h_factor=h,local_air_maxh_mm=.22*h,new_geometry=True,outer_half_width_mm=L*1000,strip_z_mm=c['numerics']['local_air_strip_z_mm'],near_air_half_width_mm=c['numerics']['near_air_half_width_mm'],ndof=fes.ndof,elements=mesh.ne,material_labels=list(mesh.GetMaterials()),removed_regions=removed,geometry_sha256=hashlib.sha256((R/'config/case.json').read_bytes()).hexdigest(),mesh_sha256=hashlib.sha256((path/'mesh.vol').read_bytes()).hexdigest())
 p=path/'mesh_metadata.json';tmp=p.with_suffix('.pending');tmp.write_text(json.dumps(data,indent=2)+'\n');os.replace(tmp,p)
 print(json.dumps(dict(stage='mesh_complete',case=label,ndof=fes.ndof,elements=mesh.ne,mesh_s=data['mesh_s'],removed_regions=removed)),flush=True)
