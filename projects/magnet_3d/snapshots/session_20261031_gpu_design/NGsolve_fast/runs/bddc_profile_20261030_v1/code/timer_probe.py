"""Tiny one-thread timer probe; no optimizer or physical field solve."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
import time,json
from pathlib import Path
import ngsolve as ng
from netgen.csg import unit_cube

ng.SetNumThreads(1)
mesh=ng.Mesh(unit_cube.GenerateMesh(maxh=.4))
fes=ng.H1(mesh,order=2,dirichlet='.*')
u,v=fes.TnT()
a=ng.BilinearForm(ng.grad(u)*ng.grad(v)*ng.dx,symmetric=True)
pre=ng.Preconditioner(a,'bddc')
phi=ng.GridFunction(fes)
def snapshot():
    return {r['name']:dict(r) for r in ng.Timers()}
records=[]
for repeat in range(3):
    before=snapshot();start=time.time_ns();mono=time.perf_counter()
    with ng.TaskManager():
        inner_start=snapshot()
        a.AssembleLinearization(phi.vec)
        inner_end=snapshot()
    elapsed=time.perf_counter()-mono;real=(time.time_ns()-start)*1e-9
    after=snapshot()
    selected={}
    for key,row in after.items():
        if any(x in key.lower() for x in ('bddc','cholesky','assemble','factor')):
            selected[key]={
                'outside_delta_time':row['time']-before.get(key,{}).get('time',0),
                'outside_delta_counts':row['counts']-before.get(key,{}).get('counts',0),
                'inside_delta_time':inner_end.get(key,{}).get('time',0)-inner_start.get(key,{}).get('time',0),
                'inside_delta_counts':inner_end.get(key,{}).get('counts',0)-inner_start.get(key,{}).get('counts',0),
            }
    records.append(dict(repeat=repeat,realtime_seconds=real,monotonic_seconds=elapsed,timers=selected))
out=dict(threads=1,BLAS_threads=1,DOF=fes.ndof,records=records,new_physical_solves=0)
path=Path(__file__).resolve().parents[1]/'results/timer_probe.json'
path.write_text(json.dumps(out,indent=2)+'\n',encoding='utf8')
print(json.dumps(out,indent=2))
