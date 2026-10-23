"""Short FD throughput comparison after fixing shared progress-file collision."""
import time,json
from bounded_cpu_trials import start,finish,ROOT
results={}
for strategy,threads,parallel in [('serial8_v2',8,False),('parallel4_v2',4,True)]:
    t=time.perf_counter();jobs=[];vals=[]
    for sign in [1,-1]:
        tag=f'FD_{strategy}_{"plus" if sign==1 else "minus"}';p,f=start(tag,threads,'evaluate','depth60_coarse_p2',[sign*.00025,0,0,0])
        if parallel:jobs.append((p,f,tag))
        else:vals.append(finish(p,f,tag))
    if parallel:
        errors=[]
        for job in jobs:
            try:vals.append(finish(*job))
            except Exception as exc:errors.append(repr(exc))
        if errors:raise RuntimeError(errors)
    results[strategy]={'external_pair_wall_s':time.perf_counter()-t,'evaluations':vals,'processes':2 if parallel else 1,'threads_each':threads}
    print(json.dumps({'strategy':strategy,'pair_wall_s':results[strategy]['external_pair_wall_s']}),flush=True)
    (ROOT/'results/FD_process_comparison.json').write_text(json.dumps(results,indent=2))
results['speedup']=results['serial8_v2']['external_pair_wall_s']/results['parallel4_v2']['external_pair_wall_s']
results['purpose']='Same central FD pair at +/-0.00025 rad in component0; p2 ext160, total NGSolve thread budget8. Includes independent process starts/setup/solve/output. Not a p4 or multi-node scaling claim.'
(ROOT/'results/FD_process_comparison.json').write_text(json.dumps(results,indent=2));print(json.dumps({'speedup':results['speedup']}),flush=True)
