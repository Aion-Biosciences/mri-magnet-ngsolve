"""Small timer diagnostic on an unused NUMA-1 core; not a benchmark solve."""
import json,os,time
from pathlib import Path
os.sched_setaffinity(0,{24});os.nice(10)
import ngsolve as ng
import pyngcore as core
from netgen.occ import unit_cube
B=Path(__file__).resolve().parent
ng.SetNumThreads(1)
def times():return {r['name']:r['time'] for r in ng.Timers() if r['name'] in ['BDDC Finalize','controlled_wall_30ms']}
mesh=ng.Mesh(unit_cube.GenerateMesh(maxh=.5));fes=ng.H1(mesh,order=3,dirichlet='.*')
assert fes.ndof<15000
a=ng.BilinearForm(fes);u,v=fes.TnT();a+=ng.grad(u)*ng.grad(v)*ng.dx
pre=ng.Preconditioner(a,'bddc');timer=core.Timer('controlled_wall_30ms')
rows=[]
with ng.TaskManager():
    start=time.perf_counter()
    with timer:time.sleep(.03)
    rows.append({'label':'controlled_sleep','wall':time.perf_counter()-start,'native':times()})
    for i in range(3):
        before=times();start=time.perf_counter();a.Assemble();wall=time.perf_counter()-start;after=times()
        rows.append({'label':'assembly_'+str(i),'wall':wall,'native_before':before,'native_after':after,
                     'BDDC_native_delta':after.get('BDDC Finalize',0)-before.get('BDDC Finalize',0)})
r={'DOF':fes.ndof,'rows_inside_TaskManager':rows,'after_TaskManager':times(),'timers_are_unvalidated_diagnostics':True}
(B/'results/timer_diagnostic.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
