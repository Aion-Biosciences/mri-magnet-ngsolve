"""Geometry extension only: no magnetic field solve or GPU initialization."""
import json,sys,time
from pathlib import Path
import numpy as np
import ngsolve as ng
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'gui'))
from magnet_gui.solver_adapter import export_case,roi_points
from magnet_gui.solver_curved_motion import CurvedBoundaryMotion
ng.SetNumThreads(1)
run=Path(__file__).resolve().parents[1]
p=json.loads((run/'output/project.json').read_text(encoding='utf-8'))
e=export_case(p);m=ng.Mesh(str(run/'output/mesh.vol'))
points,_=roi_points(e['cfg']);xyz=points*.001
mapped=m(xyz[:,0],xyz[:,1],xyz[:,2])
motion=CurvedBoundaryMotion(m,p,e['initial_rad'],mapped['nr'])
started=time.perf_counter()
field=motion.make(1)
roi_values=np.asarray(field(mapped)).reshape(-1,3)
record={'new_field_solves':0,'wall_s':time.perf_counter()-started,'high_dof':field.space.ndof,
        'ROI_max_m_per_rad':float(np.max(np.abs(roi_values))),'diagnostics':motion.diagnostics}
(run/'output/motion.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
print(json.dumps(record,ensure_ascii=True))
