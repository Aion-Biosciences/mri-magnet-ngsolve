"""Additional p6 evidence required by actual expanded-D45 h-refinement failures."""
import time,gc
from validate_d45 import *

def main():
 start=time.perf_counter();jobs=[]
 for label,mat,prefix in [('flat_initial','sensors2024','primary'),('flat_initial','ma2015','sensitivity'),('previous_D35','sensors2024','primary')]:
  jobs.append(physical(label,mat,prefix,order=6,L=4.8,name=prefix+'_order6',fixed_tag=label+'_'+prefix+'_fine'))
  write_json(ROOT/'study/known_order_precompute_progress.json',{'jobs':jobs,'wall_s':time.perf_counter()-start});gc.collect()
 write_json(ROOT/'study/known_order_precompute_complete.json',{'jobs':jobs,'wall_s':time.perf_counter()-start,'overlaps_optimization':True})
 print('KNOWN ORDERS COMPLETE',time.perf_counter()-start,flush=True)
if __name__=='__main__':main()
