import time,gc
import numpy as np
from validate_d45 import ROOT,load,write_json,common_model,common_evaluate,MATERIALS

def main():
 start=time.perf_counter();results=[]
 try:
  p=np.asarray(load(ROOT/'study/optimization_summary.json')['selected_p_mm'])
  for mat,_ in MATERIALS:
   m,sig=common_model(mat,5,192,9.6);seed,ssig=common_model(mat,3,24,9.6);assert sig==ssig
   results.append(common_evaluate(m,seed,sig,mat,'optimized',p,5,9.6));del m,seed;gc.collect()
  write_json(ROOT/'study/optimized_common_precompute_complete.json',{'results':results,'wall_s':time.perf_counter()-start,'overlaps_independent_validation':True})
  print('OPTIMIZED COMMON COMPLETE',time.perf_counter()-start,flush=True)
 except Exception as exc:write_json(ROOT/'study/optimized_common_precompute_failed.json',{'error':repr(exc)});raise
if __name__=='__main__':main()
