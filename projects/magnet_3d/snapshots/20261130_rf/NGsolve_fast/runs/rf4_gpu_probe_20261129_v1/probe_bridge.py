import json
from pathlib import Path
import sys
import time
import numpy as np
from scipy.sparse import csr_matrix
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'gui'))
from magnet_gui.rf_gpu_backend import factorize,terminate_gpu_bridges
a=csr_matrix(np.array([[6+2j,1-3j,0,2j],[2+1j,9-1j,4+2j,0],[0,2-1j,7+5j,1],[1+2j,0,3j,8-3j]],complex))
b=np.array([[1+2j,2j],[3-1j,3],[-2j,5+2j],[4+5j,-1j]])
start=time.perf_counter()
f=factorize(a,work_directory=Path(__file__).parent)
with f:
    x=f.solve(b)
record=dict(report=f.report,residual=float(np.linalg.norm(a@x-b)/np.linalg.norm(b)),
    difference=float(np.linalg.norm(x-np.linalg.solve(a.toarray(),b))/np.linalg.norm(x)),
    elapsed_s=time.perf_counter()-start,cleanup=terminate_gpu_bridges(Path(__file__).parent))
assert record['residual']<1e-12 and record['cleanup']
(Path(__file__).parent/'bridge.json').write_text(json.dumps(record,indent=2))
print(json.dumps(record,indent=2))
