"""Export verified solver-unit yoke with correct millimetre STEP coordinates."""
import json,sys,hashlib
from pathlib import Path
import numpy as np
import ngsolve as ng
from netgen.occ import Pnt
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_depth62_z36_20261101_v2';sys.path.insert(0,str(R/'code'))
from design3d import build
from geometry3d import yoke_shape
ng.SetNumThreads(1)
t=json.loads((R/'config/geometry_template.json').read_text());x=json.loads((R/'results/selected_candidate.json').read_text())['angles_rad']
cfg=build(t,x);pieces=list(yoke_shape(cfg['layout']['solids'][0]).solids);fused=pieces[0]
for p in pieces[1:]:fused=fused+p
mm=fused.Scale(Pnt(0,0,0),1000.);assert abs(mm.mass/fused.mass/1e9-1)<1e-10
coords=np.array([[float(v.p[i]) for i in range(3)] for v in mm.vertices]);dimensions=np.ptp(coords,axis=0)
np.testing.assert_allclose(dimensions,[80,62,12],rtol=0,atol=1e-7)
target=R/'output/yoke_final.step';mm.WriteStep(str(target))
assert 'SI_UNIT(.MILLI.,.METRE.)' in target.read_text()
out=dict(STEP_units='millimetres',dimensions_xyz_mm=dimensions.tolist(),volume_mm3=float(mm.mass),solids=len(mm.solids),
 source_solver_units='metres',export_scale=1000,physical_geometry_changed=False,new_field_solves=0,sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
 manufacturing_certified=False)
(R/'output/yoke_final_step_metadata.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out))
