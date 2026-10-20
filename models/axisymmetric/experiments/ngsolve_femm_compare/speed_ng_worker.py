import time,json
from pathlib import Path
t=time.perf_counter()
import axisym as a
import ngsolve as ng
import numpy as np
imports=time.perf_counter()-t
out=[]
for k in range(3):
    start=time.perf_counter();r=a.solve('D80_H40_flat',3.84,1.,3,1e-10,tag=f'speed_ng_repeat_{k+1}',sample_sizes=(192,))
    out.append({'repeat':k+1,'import_s':imports if k==0 else 0,'pipeline_s':time.perf_counter()-start,'result':r})
(a.BASE/'speed/ng_worker_results.json').write_text(json.dumps(out,indent=2))
