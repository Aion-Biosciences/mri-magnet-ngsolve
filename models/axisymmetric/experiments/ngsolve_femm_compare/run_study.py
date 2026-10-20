"""One process, one NGSolve thread, resumable convergence study."""
import time,json,traceback
from pathlib import Path
from axisym import solve,BASE
start=time.perf_counter();jobs=[]
for case in ['D80_H40_flat','D50_H25_best']:
    for h,p in [(1,2),(1,3),(1,4),(.5,3),(.5,4),(.25,4)]:
        jobs.append(dict(case_name=case,L=.24,h=h,order=p,tol=1e-10,boundary='femm_kelvin',tag=f'{case}_kelvin_h{h:g}_p{p}'))
    for tol in [1e-5,1e-7,1e-12]:
        jobs.append(dict(case_name=case,L=.24,h=.5,order=4,tol=tol,boundary='femm_kelvin',tag=f'{case}_kelvin_tol{tol:g}'))
    for L in [.24,.48,.96,1.92,3.84]:
        jobs.append(dict(case_name=case,L=L,h=.5,order=4,tol=1e-10,boundary='finite',tag=f'{case}_finite_L{L:g}'))
    jobs.append(dict(case_name=case,L=3.84,h=.25,order=4,tol=1e-10,boundary='finite',tag=f'{case}_finite_L3.84_h0.25'))
summary=[]
for job in jobs:
    path=BASE/'results'/job['tag']/'result.json'
    if path.exists():result=json.loads(path.read_text())
    else:
        try:result=solve(**job)
        except Exception as e:
            print(traceback.format_exc(),flush=True);result={'error':str(e),'job':job}
    summary.append({'tag':job['tag'],**result})
    (BASE/'study_summary.json').write_text(json.dumps({'wall_seconds':time.perf_counter()-start,'runs':summary},indent=2))
print('STUDY COMPLETE',time.perf_counter()-start,flush=True)
