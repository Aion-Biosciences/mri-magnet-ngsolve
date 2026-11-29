"""Actual tiny GPU lifecycle tests; no FEM, no installations."""
import json
from pathlib import Path
import sys
import time
import numpy as np
from scipy.sparse import csr_matrix
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'gui'))
from magnet_gui.rf_gpu_backend import factorize,terminate_gpu_bridges
work=Path(__file__).parent
a=csr_matrix(np.array([[0,1+1j],[1+1j,0]],complex));b=np.array([2+3j,5-1j])
report={}
f=factorize(a,work_directory=work)
with f:
    x=f.solve(b)
report['complex_symmetric_indefinite_residual']=float(np.linalg.norm(a@x-b)/np.linalg.norm(b))
assert report['complex_symmetric_indefinite_residual']<1e-12
try:
    factorize(a,work_directory=work,max_gpu_memory_bytes=1)
except RuntimeError as e:
    report['memory_refusal']=str(e)
    assert 'memory' in str(e).lower()
else:raise AssertionError('Impossible GPU budget was accepted')
f=factorize(a,work_directory=work)
t=time.perf_counter()
assert terminate_gpu_bridges(work,timeout_s=5.)
f.close()
report['explicit_cleanup_s']=time.perf_counter()-t
f=factorize(a,work_directory=work)
f._heartbeat_end.set();f._heartbeat.join(timeout=2.)
t=time.perf_counter()
f._process.wait(timeout=20.)
report['lost_parent_exit_s']=time.perf_counter()-t
status=json.loads((f.directory/'status.json').read_text())
assert status['phase']=='parent_heartbeat_expired'
report['lost_parent_phase']=status['phase'];report['lost_parent_exit_code']=f._process.returncode
f.close()
assert terminate_gpu_bridges(work)
report['all_owned_processes_stopped']=True
(work/'lifecycle.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
