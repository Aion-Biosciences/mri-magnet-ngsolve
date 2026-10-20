"""Serial additional sensitivity solves; do not compete with the primary air phase."""
import time
from validate_h20 import ROOT,physical,load,write_json,air_token
def main():
    deadline=time.monotonic()+1200
    while True:
        base=load(ROOT/'study/flat_precompute_complete.json')
        if len(base.get('phase_wall_s',[]))>=3:break
        if time.monotonic()>deadline:raise RuntimeError('Primary air precomputation did not complete; no duplicate solve started')
        time.sleep(2)
    start=time.perf_counter();jobs=list(base['jobs'])
    for L in [9.6,19.2]:
        jobs.append(physical('flat_initial','ma2015','sensitivity',h=.25,order=5,L=L,name=f'sensitivity_domain_L{air_token(L)}_p5'))
        write_json(ROOT/'study/flat_sensitivity_air_precompute_progress.json',{'jobs':jobs,'wall_s':time.perf_counter()-start})
    elapsed=time.perf_counter()-start
    write_json(ROOT/'study/flat_precompute_complete.json',{'jobs':jobs,'wall_s':base['wall_s']+elapsed,'phase_wall_s':base['phase_wall_s']+[elapsed],'overlaps_optimization':True,'note':'Separate computation phases overlap optimization. Overall elapsed time is recorded separately.'})
    print('FLAT SENSITIVITY AIR PRECOMPUTE COMPLETE',elapsed,flush=True)
if __name__=='__main__':main()
