"""Flat primary air-domain checks while the independent optimization continues."""
import time
from validate_h20 import ROOT,physical,load,write_json,air_token
def main():
    start=time.perf_counter();base=load(ROOT/'study/flat_precompute_complete.json');jobs=list(base['jobs'])
    for L in [9.6,19.2]:
        jobs.append(physical('flat_initial','sensors2024','primary',h=.25,order=5,L=L,name=f'primary_domain_L{air_token(L)}_p5'))
        write_json(ROOT/'study/flat_air_precompute_progress.json',{'jobs':jobs,'wall_s':time.perf_counter()-start})
    elapsed=time.perf_counter()-start
    write_json(ROOT/'study/flat_precompute_complete.json',{'jobs':jobs,'wall_s':base['wall_s']+elapsed,'phase_wall_s':base.get('phase_wall_s',[base['wall_s']])+[elapsed],'overlaps_optimization':True,'note':'Separate computation phases overlap optimization. Overall elapsed time is recorded separately.'})
    print('FLAT AIR PRECOMPUTE COMPLETE',elapsed,flush=True)
if __name__=='__main__':main()
