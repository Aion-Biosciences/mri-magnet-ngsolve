import time,json,sys
from pathlib import Path
import numpy as np
import ngsolve as ng
R=Path(__file__).resolve().parent;ng.SetNumThreads(1)
m=ng.Mesh(str(R/'meshes/epoch_initial.vol'));f=ng.H1(m,order=1);a=ng.GridFunction(f);b=ng.GridFunction(f)
data=np.arange(m.nv,dtype=float)/m.nv;t=time.perf_counter()
for v in m.vertices:a.vec[f.GetDofNrs(v)[0]]=data[v.nr]
legacy=time.perf_counter()-t;t=time.perf_counter();d=np.array([f.GetDofNrs(v)[0] for v in m.vertices]);b.vec.FV().NumPy()[d]=data
vector=time.perf_counter()-t;err=float(np.max(abs(a.vec.FV().NumPy()-b.vec.FV().NumPy())));assert err==0
out=dict(vertices=m.nv,legacy_s=legacy,vectorized_with_index_build_s=vector,max_absolute_difference=err,passed=True)
(R/'results/map_assignment_test.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
