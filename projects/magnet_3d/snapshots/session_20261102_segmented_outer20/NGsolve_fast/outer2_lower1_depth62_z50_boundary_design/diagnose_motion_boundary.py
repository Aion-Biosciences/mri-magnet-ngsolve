"""Read the failed candidate mesh and localize incompatible boundary velocities."""
import json,sys
from pathlib import Path
import numpy as np
import ngsolve as ng
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer2_lower1_depth62_z50_20261102_v2';sys.path.insert(0,str(R/'code'))
from adjoint import GeometryMotion
ng.SetNumThreads(1)
folder=R/'evaluations/eval_0003_3d21893f2cd4ed24_linesearch';cfg=json.loads((folder/'config/case3d.json').read_text());samples=dict(np.load(folder/'results/field/ROI.npz'))
with ng.TaskManager():
 mesh=ng.Mesh(str(folder/'results/field/mesh.vol'));motion=GeometryMotion(mesh,cfg,samples['mapped_nr']);bad=[]
 for j in (27,28):
  direction=np.eye(29)[j];done={}
  for name,nodes in motion.solid_nodes.items():
   values=motion.solid_displacement(name,motion.coords[nodes],direction=direction)
   for n,val in zip(nodes,values):
    if int(n) in done and np.max(abs(val-done[int(n)][1]))>1e-10:
     other,prior=done[int(n)];bad.append(dict(variable=j,node=int(n),xyz_mm=(motion.coords[n]*1000).tolist(),first_material=other,second_material=name,first_velocity_m_per_rad=prior.tolist(),second_velocity_m_per_rad=val.tolist()))
    else:done[int(n)]=(name,val)
 out=dict(physical_outer_angles_deg=cfg['outer_angles_deg'],shape_bounds_rad=json.loads((R/'config/experiment.json').read_text())['angle_bounds_rad'][-2:],mismatches=bad,
  explanation='At outer alpha upper bound, endpoint z=-20sin(alpha)=-9mm coincides with fixed slit floor. Current bottom-mask assigns zero vertical steel motion while rigid magnet contact requires nonzero motion. One-sided topology opens an upper sliver; existing conforming mesh mapping is not differentiable at this boundary.',new_field_solves=0)
 (R/'validation/motion_boundary_failure.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
