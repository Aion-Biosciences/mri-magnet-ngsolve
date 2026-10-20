"""Reuse the final common-reference flat fields when order five/L9.6 is selected."""
import gc,time
import numpy as np
from validate_h20 import ROOT,load,write_json,common_model,common_evaluate,MATERIALS
def main():
    deadline=time.monotonic()+1800
    while True:
        base=load(ROOT/'study/flat_precompute_complete.json')
        if len(base.get('phase_wall_s',[]))>=4:break
        if time.monotonic()>deadline:raise RuntimeError('Sensitivity air precomputation did not complete; no common solve started')
        time.sleep(2)
    start=time.perf_counter();results=[]
    for mat,_ in MATERIALS:
        m,sig=common_model(mat,5,192,9.6);seed,ssig=common_model(mat,3,24,9.6);assert sig==ssig
        results.append(common_evaluate(m,seed,sig,mat,'flat_initial',np.zeros(10),5,9.6))
        write_json(ROOT/'study/flat_common_precompute_progress.json',{'results':results,'wall_s':time.perf_counter()-start})
        del m,seed;gc.collect()
    elapsed=time.perf_counter()-start
    write_json(ROOT/'study/flat_common_precompute_complete.json',{'results':results,'wall_s':elapsed})
    base['wall_s']+=elapsed;base['phase_wall_s'].append(elapsed);write_json(ROOT/'study/flat_precompute_complete.json',base)
    print('FLAT COMMON PRECOMPUTE COMPLETE',elapsed,flush=True)
if __name__=='__main__':main()
