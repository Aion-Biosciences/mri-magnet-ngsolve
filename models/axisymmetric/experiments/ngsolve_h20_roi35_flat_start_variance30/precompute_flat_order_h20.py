"""Calculate required order-five flat references without touching optimization files."""
import time
from validate_h20 import ROOT,physical,load,write_json
def main():
    start=time.perf_counter();old=load(ROOT/'study/flat_precompute_complete.json');archive=ROOT/'study/flat_precompute_base.json'
    if not archive.exists():write_json(archive,old)
    old=load(archive);jobs=list(old['jobs'])
    for mat,prefix in [('sensors2024','primary'),('ma2015','sensitivity')]:
        jobs.append(physical('flat_initial',mat,prefix,h=.25,order=5,name=prefix+'_order5',fixed=True))
        write_json(ROOT/'study/flat_order_precompute_progress.json',{'jobs':jobs,'wall_s':time.perf_counter()-start})
    elapsed=time.perf_counter()-start
    write_json(ROOT/'study/flat_precompute_complete.json',{'jobs':jobs,'wall_s':old['wall_s']+elapsed,'phase_wall_s':[old['wall_s'],elapsed],'overlaps_optimization':True,'note':'Sum of two separate computation phases; overlap optimization. Overall elapsed time is recorded separately.'})
    print('FLAT ORDER5 PRECOMPUTE COMPLETE',elapsed,flush=True)
if __name__=='__main__':main()
