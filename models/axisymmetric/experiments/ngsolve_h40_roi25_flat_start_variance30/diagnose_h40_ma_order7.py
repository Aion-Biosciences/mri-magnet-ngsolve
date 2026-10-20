import time
from refine_h40_order import ROOT,physical,arrays,differences,load,write_json
start=time.perf_counter()
job=physical('flat_initial','ma2015','sensitivity',7);out={'job':job,'comparisons':[]}
for tag in ['flat_initial_sensitivity_extra_order','flat_initial_sensitivity_order6']:
    low=load(ROOT/'results'/tag/'result.json');high=job['result'];delta=high['metrics']['192']['rms_ppm']-low['metrics']['192']['rms_ppm'];fd=differences(arrays(tag),arrays(job['tag']))
    out['comparisons'].append({'old_order':low['order'],'new_order':7,'RMS_change_ppm':delta,'weighted_field_difference_RMS':fd,'passed':abs(delta)<.01 and fd['residual_ppm']<.02})
out['wall_s']=time.perf_counter()-start;write_json(ROOT/'verification/ma2015_order7_diagnosis.json',out);print(out['comparisons'],flush=True)
