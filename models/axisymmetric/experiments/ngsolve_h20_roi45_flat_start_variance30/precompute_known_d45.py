import time,gc
from validate_d45 import *
def main():
    start=time.perf_counter();jobs=[];common=[]
    def remember(job):
        jobs.append(job);write_json(ROOT/'study/known_shape_precompute_progress.json',{'jobs':jobs,'common':common,'wall_s':time.perf_counter()-start});return job
    prepare_known_shapes(remember)
    for mat,_ in MATERIALS:
        m,sig=common_model(mat,5,192,9.6);seed,ssig=common_model(mat,3,24,9.6);assert sig==ssig
        for label,p in known_params().items():
            common.append(common_evaluate(m,seed,sig,mat,label,p,5,9.6));write_json(ROOT/'study/known_shape_precompute_progress.json',{'jobs':jobs,'common':common,'wall_s':time.perf_counter()-start})
        del m,seed;gc.collect()
    result={'jobs':jobs,'common':common,'wall_s':time.perf_counter()-start,'overlaps_optimization':True,'note':'Only independent saved physical fields are reused; every metric is freshly integrated over D45. Common fields use the new D45-refined mesh.'}
    write_json(ROOT/'study/initial_forward_precompute_complete.json',result);print('KNOWN SHAPE PRECOMPUTE COMPLETE',result['wall_s'],flush=True)
if __name__=='__main__':main()
