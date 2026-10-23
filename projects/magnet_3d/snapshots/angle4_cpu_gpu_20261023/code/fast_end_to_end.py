"""Paired CPU / CUDA-action complete nearby solves with scalar AD gradient."""
import time
ENTRY=time.perf_counter()
import argparse,json,threading,traceback
import numpy as np
import ngsolve as ng
from contracted_gradient import FastShape
from hybrid_end_to_end import Hybrid
from angle_shape import ROOT,dump,utc,close
from gpu_fem_trial import GPUutil
class FastHybrid(FastShape,Hybrid):pass
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--tag',required=True);ap.add_argument('--gpu',action='store_true');a=ap.parse_args();a.threads=8;a.model='depth60_boundary480_p4';a.mode='fast_full'
    ref=json.loads((ROOT/'results/production_nearby_8/result.json').read_text());delta=np.array(ref['base']['delta_angles_rad']);ng.SetNumThreads(8);b=(FastHybrid if a.gpu else FastShape)(a);stop=threading.Event();samples=[]
    def watch():
        while not stop.is_set():
            try:samples.append(GPUutil());dump(b.out/'GPU_samples.json',samples)
            except Exception as e:samples.append({'error':repr(e)})
            if stop.wait(1):break
    wt=threading.Thread(target=watch,daemon=True);wt.start()
    try:
        with ng.TaskManager():
            b.setup();b.make_roi();b.prepare_shape();forward,state,rhs=b.solve(delta,'reference');grad=b.gradient(rhs)
            c=np.load(ROOT/'results/production_nearby_8/base_data.npz')['coeff'];B=(b.G@state).reshape(-1,3);Bc=(b.G@c).reshape(-1,3);gref=np.array(ref['gradient']['gradient_per_rad']);g=np.array(grad['gradient_per_rad'])
            diff={'B_max_absolute_T':float(np.max(abs(B-Bc))),'B_relative_L2':float(np.linalg.norm(B-Bc)/np.linalg.norm(Bc)),'CV_difference_ppm':forward['CV_ppm']-ref['base']['CV_ppm'],'gradient_relative_L2':float(np.linalg.norm(g-gref)/np.linalg.norm(gref)),'gradient_max_absolute_per_rad':float(np.max(abs(g-gref)))}
            assert diff['B_relative_L2']<1e-10 and diff['gradient_relative_L2']<1e-8,diff
            b.phi.Save(str(b.out/'candidate.sol'));np.savez_compressed(b.out/'candidate_data.npz',coeff=state,gradient=g)
            result={'complete':True,'utc':utc(),'DOF':b.fes.ndof,'threads':8,'GPU_action':a.gpu,'forward':forward,'gradient':grad,'differences_vs_full_CPU_vectors':diff,'forward_plus_gradient_s':forward['wall_s']+grad['wall_s'],'memory':close(b),'module_entry_total_s':time.perf_counter()-ENTRY,'scope':'Identical nearby rigid-body angles; saved baseline warm start. Scalar AD contraction replaces full Rtheta vectors. Timings include GPU setup/CSR exports/transfers when GPU_action=true; element work and BDDC remain CPU. No mesh generation, no volume objective.'}
            if a.gpu:result.update(GPU=b.bridge.cuda.info,GPU_matrix_updates=b.bridge.records,GPU_Mult_calls=b.bridge.host.calls,GPU_Mult_transfer_kernel_s=b.bridge.host.wall_s)
            dump(b.out/'result.json',result);b.emit('fast_full_complete',GPU_action=a.gpu,total_s=result['forward_plus_gradient_s'],differences=diff)
    except BaseException as e:
        dump(b.out/'failure.json',{'utc':utc(),'error':repr(e)});(b.out/'failure.log').write_text(traceback.format_exc());raise
    finally:
        if a.gpu and b.bridge:b.bridge.cuda.close()
        stop.set();wt.join()
        if not b.stop.is_set():close(b)
if __name__=='__main__':main()
