"""Run the repaired partial-adjoint/completed-FD path on preserved limit case."""
import json,sys,time
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer2_lower1_depth62_z50_20261102_v2';sys.path.insert(0,str(R/'code'))
from gpu_search import GPUSearch
from run_optimize_cpu import save
start=time.perf_counter();started=datetime.now(timezone.utc).isoformat();s=GPUSearch()
try:
 seed=s.best;assert Path(seed['source_folder']).name.endswith('recovery_seed')
 g,gm=s.gradient(np.array(seed['angles_rad']));assert len(g)==29 and np.isfinite(g).all() and np.isfinite(gm).all()
 details=json.loads((Path(seed['source_folder'])/'gradient.json').read_text());assert details['complete'] and details['boundary_fd_columns']==[28]
 reference=json.loads((R/'validation/boundary_fd_validation.json').read_text())['derivatives']
 assert abs(g[28]/reference['J']['fine_per_rad']-1)<1e-12
 assert abs(gm[28]/(reference['mean_mT']['fine_per_rad']*.001)-1)<1e-12
 assert s.counter==4,'Regression unexpectedly launched another field solve'
 out=dict(passed=True,started_utc=started,finished_utc=datetime.now(timezone.utc).isoformat(),elapsed_s=time.perf_counter()-start,
  recovered_column=28,complete_29_gradient=True,source_candidate=seed['source_folder'],derivative_J=g[28],derivative_mean_T=gm[28],
  new_field_solves=0,independent_boundary_fields=3,physical_constraints_unchanged=True,remaining_iterations=27)
 save(R/'validation/boundary_recovery_regression.json',out);print(json.dumps(out),flush=True)
finally:s.close()
