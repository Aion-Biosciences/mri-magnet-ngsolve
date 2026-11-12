"""One-thread initial exactCAD and all-angle enclosure preflight; no FEM."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import ast,json,time,datetime,itertools,hashlib
import numpy as np
import ngsolve as ng
from model27 import *
from geometry3d import cad
ng.SetNumThreads(1);start=time.monotonic()
cfg=build();(ROOT/'config/case3d.json').write_text(json.dumps(cfg,indent=2)+'\n')
assert len(cfg['magnets'])==98 and len(cfg['design_variables'])==27
for name in ['steel',*OUTERS]:
    assert next(d for d in cfg['layout']['solids'] if d['name']==name)==next(d for d in SOURCE['layout']['solids'] if d['name']==name)
_,_,checks=cad(cfg)
inners=[d for d in cfg['layout']['solids'] if d['name'].startswith('inner')]
def yg(a,b):return max(a[0]-b[1],b[0]-a[1],0.)
envelope=[]
for a,b in itertools.combinations(inners,2):
    planar=max(0.,np.linalg.norm(np.array(a['center_xz_mm'])-b['center_xz_mm'])-(a['section_side_mm']+b['section_side_mm'])/np.sqrt(2))
    envelope.append(float(np.hypot(planar,yg(a['y_interval_mm'],b['y_interval_mm']))))
assert min(envelope)>=.5 and 4.55-5/np.sqrt(2)>=.5
for p in (ROOT/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
for item in json.loads((ROOT/'source/bootstrap.json').read_text())['unchanged_solver_files']:
    assert hashlib.sha256((ROOT/'code'/item['name']).read_bytes()).hexdigest()==item['sha256']
record=dict(passed=True,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),wall_s=time.monotonic()-start,
    fixed_outer_and_yoke_exactly_equal_source=True,geometry_cases=[dict(label='initial',**checks)],all_angle_inner_gap_mm=min(envelope),
    all_angle_inner_yoke_gap_mm=4.55-5/np.sqrt(2),core_solver_hashes_unchanged=True,new_FEM_solves=0)
(ROOT/'validation/preparation.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record),flush=True)
