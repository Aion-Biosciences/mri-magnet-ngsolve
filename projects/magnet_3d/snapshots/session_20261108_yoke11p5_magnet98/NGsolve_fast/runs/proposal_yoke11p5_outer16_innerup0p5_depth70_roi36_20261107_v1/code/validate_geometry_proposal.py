"""One-thread exact OCC solids/contact check, with no mesh or FEM solve."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
from pathlib import Path
import datetime,json,time
import ngsolve as ng
ng.SetNumThreads(1)
from geometry3d_proposal import cad
R=Path(__file__).resolve().parents[1]
cfg=json.loads((R/'config/proposal_case3d.json').read_text());t=time.perf_counter()
objects,volumes,checks=cad(cfg)
assert checks['one_connected_yoke'] and checks['no_positive_volume_overlap']
assert checks['remaining_yoke_mm']>=3. and checks['minimum_noncontact_gap_mm']>=.5
checks.update(passed=True,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),wall_s=time.perf_counter()-t,
              CPU_threads=1,new_FEM_solves=0,new_meshes=0,source='Exact OpenCascade intersections, distances and volumes')
(R/'validation/exact_CAD.json').write_text(json.dumps(checks,indent=2)+'\n')
print(json.dumps({k:checks[k] for k in ['passed','one_connected_yoke','no_positive_volume_overlap','minimum_noncontact_gap_mm','remaining_yoke_mm','wall_s','new_FEM_solves']}),flush=True)
