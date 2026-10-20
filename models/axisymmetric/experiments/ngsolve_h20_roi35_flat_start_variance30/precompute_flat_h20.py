"""Independent flat reference solves can run while the optimization proceeds."""
import time
import numpy as np
from validate_h20 import ROOT,physical,make_case,write_json
def main():
    start=time.perf_counter();make_case('flat_initial',np.zeros(10));jobs=[]
    specs=[('sensors2024','primary',1.,3,1e-11,4.8,'coarse'),('sensors2024','primary',.5,4,1e-11,4.8,'medium'),('sensors2024','primary',.25,4,1e-11,4.8,'fine'),('ma2015','sensitivity',.5,4,1e-11,4.8,'medium'),('ma2015','sensitivity',.25,4,1e-11,4.8,'fine'),('sensors2024','primary',.5,4,1e-13,4.8,'tight'),('sensors2024','primary',.5,4,1e-11,9.6,'large_domain')]
    for mat,prefix,h,order,tol,L,name in specs:
        jobs.append(physical('flat_initial',mat,prefix,h,order,tol,L,prefix+'_'+name))
        write_json(ROOT/'study/flat_precompute_progress.json',{'jobs':jobs,'wall_s':time.perf_counter()-start,'overlaps_optimization':True})
    write_json(ROOT/'study/flat_precompute_complete.json',{'jobs':jobs,'wall_s':time.perf_counter()-start,'overlaps_optimization':True,'note':'This phase can overlap optimization; do not add phase wall times as an overall elapsed time.'})
    print('FLAT PRECOMPUTE COMPLETE',time.perf_counter()-start,flush=True)
if __name__=='__main__':main()
