"""Complete the disjoint common-field solves while physical-domain checks run."""
import time,gc
import numpy as np
from validate_h20 import ROOT,load,write_json,common_model,common_evaluate,MATERIALS
def main():
    start=time.perf_counter();p=np.asarray(load(ROOT/'study/optimization_summary.json')['selected_p_mm']);results=[]
    for mat,_ in MATERIALS:
        m,sig=common_model(mat,5,192,9.6);seed,ssig=common_model(mat,3,24,9.6);assert sig==ssig
        results.append(common_evaluate(m,seed,sig,mat,'optimized',p,5,9.6))
        write_json(ROOT/'study/optimized_common_precompute_progress.json',{'results':results,'wall_s':time.perf_counter()-start})
        del m,seed;gc.collect()
    record={'results':results,'wall_s':time.perf_counter()-start,'overlaps_independent_validation':True}
    write_json(ROOT/'study/optimized_common_precompute_complete.json',record)
    flat=load(ROOT/'study/flat_common_precompute_flat_only_complete.json');flat['additional_optimized_precompute']=record
    # This is also the already-running validator's join marker. It is published
    # only after every common result/field file is complete.
    write_json(ROOT/'study/flat_common_precompute_complete.json',flat)
    print('OPTIMIZED COMMON PRECOMPUTE COMPLETE',record['wall_s'],flush=True)
if __name__=='__main__':main()
