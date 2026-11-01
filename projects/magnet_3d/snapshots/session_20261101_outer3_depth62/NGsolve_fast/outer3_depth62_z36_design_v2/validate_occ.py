"""One-thread geometry/mesh checks only; no field solves."""
import json,sys,time
from pathlib import Path
import numpy as np
import ngsolve as ng
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_depth62_z36_20261101_v2';sys.path.insert(0,str(R/'code'))
from design3d import build
from geometry3d import make_geometry
from adjoint import GeometryMotion
ng.SetNumThreads(1)
t=json.loads((R/'config/geometry_template.json').read_text());x=np.array(json.loads((R/'config/experiment.json').read_text())['initial_x_rad'])
root=R/'validation/geometry_mesh';root.mkdir(exist_ok=False)
def emit(stage,**kw):print(json.dumps(dict(stage=stage,**kw)),flush=True)
rows=[]
with ng.TaskManager():
 for label,dx in [('equal_initial',np.zeros(30)),('different_outer',np.r_[np.zeros(27),.002,0,-.002])]:
  cfg=build(t,x+dx);mesh,meta=make_geometry(cfg,480,1.3,emit)
  roi=mesh(np.array([0.]),np.array([0.]),np.array([.036]))
  motion=GeometryMotion(mesh,cfg,roi['nr']);errors=[]
  for j in (27,28,29):
   d=np.eye(30)[j];h=1e-6
   for name,ids in motion.solid_nodes.items():
    xyz=motion.coords[ids];exact=motion.solid_displacement(name,xyz,direction=d)
    fd=(motion.solid_displacement(name,xyz,target=x+dx+h*d)-motion.solid_displacement(name,xyz,target=x+dx-h*d))/(2*h)
    err=float(np.linalg.norm(fd-exact)/max(np.linalg.norm(exact),1e-14));assert err<1e-6,(j,name,err)
    errors.append(err)
   v=motion.make(direction=d)
  row=dict(case=label,mesh=meta,geometry_motion_max_relative_error=max(errors),passed=True,NGSolve_threads=1,new_field_solves=0)
  (root/(label+'.json')).write_text(json.dumps(row,indent=2)+'\n');rows.append(row)
  emit('geometry_mesh_check_passed',case=label,volume_error=meta['maximum_relative_volume_error'],motion_error=max(errors))
(R/'validation/geometry_mesh.json').write_text(json.dumps(dict(passed=True,cases=rows),indent=2)+'\n')
