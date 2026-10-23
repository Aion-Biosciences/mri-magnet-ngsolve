"""Measured complete nearby forward+shape gradient with optional CUDA CG action.

Only sparse action is CUDA. Assembly, BDDC, residuals and AD remain CPU.
"""
import time
ENTRY=time.perf_counter()
import argparse,json,threading,traceback
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from scipy.sparse import csr_matrix
import ngsolve as ng
from ngsolve.krylovspace import CGSolver
from angle_shape import ShapeBenchmark,close,ROOT,dump,utc
from cuda_native import CUDA
from gpu_fem_trial import GPUHostMatrix,GPUutil

class Bridge:
    def __init__(self,template):
        self.cuda=CUDA();self.template=template;self.host=GPUHostMatrix(self.cuda,template);self.records=[];self.ready=False
    def update(self,K):
        t=time.perf_counter();values,col,row=K.CSR();A=csr_matrix((np.array(values),np.array(col),np.array(row)),shape=(len(self.template),len(self.template)))
        export=time.perf_counter()-t;t=time.perf_counter()
        if not self.ready:
            self.cuda.set_matrix(A);self.indices=A.indices.copy();self.indptr=A.indptr.copy();self.ready=True;kind='first allocation+structure+values'
        else:
            assert np.array_equal(self.indices,A.indices) and np.array_equal(self.indptr,A.indptr),'CSR graph changed; invalidate GPU storage'
            self.cuda.A=A;self.cuda.call('cuMemcpyHtoD_v2',self.cuda.val,A.data.ctypes.data,A.data.nbytes);kind='new values; same checked graph'
        self.records.append({'CSR_export_s':export,'matrix_upload_s':time.perf_counter()-t,'kind':kind,'bytes':A.data.nbytes})
        return self.host

class Hybrid(ShapeBenchmark):
    bridge=None
    def create_cg(self,K,**kwargs):
        if self.bridge is None:self.bridge=Bridge(self.phi.vec)
        return CGSolver(self.bridge.update(K),**kwargs)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--tag',default='hybrid_nearby_8');ap.add_argument('--threads',type=int,default=8);args=ap.parse_args();args.model='depth60_boundary480_p4';args.mode='hybrid_full'
    ref=json.loads((ROOT/'results/production_nearby_8/result.json').read_text());delta=np.array(ref['base']['delta_angles_rad']);ng.SetNumThreads(args.threads);b=Hybrid(args);stop=threading.Event();samples=[]
    def watch():
        while not stop.is_set():
            try:samples.append(GPUutil());dump(b.out/'GPU_samples.json',samples)
            except Exception as e:samples.append({'error':repr(e)})
            if stop.wait(1):break
    wt=threading.Thread(target=watch,daemon=True);wt.start()
    try:
        with ng.TaskManager():
            b.setup();b.make_roi();b.prepare_shape();forward,state,rhs=b.solve(delta,'reference');grad=b.gradient(rhs)
            c=np.load(ROOT/'results/production_nearby_8/base_data.npz')['coeff'];B=(b.G@state).reshape(-1,3);Bc=(b.G@c).reshape(-1,3)
            gcpu=np.array(ref['gradient']['gradient_per_rad']);ggpu=np.array(grad['gradient_per_rad'])
            diffs={'B_max_absolute_T':float(np.max(abs(B-Bc))),'B_relative_L2':float(np.linalg.norm(B-Bc)/np.linalg.norm(Bc)),'CV_difference_ppm':forward['CV_ppm']-ref['base']['CV_ppm'],'mean_difference_mT':forward['mean_mT']-ref['base']['mean_mT'],'gradient_relative_L2':float(np.linalg.norm(ggpu-gcpu)/np.linalg.norm(gcpu)),'gradient_max_abs_per_rad':float(np.max(abs(ggpu-gcpu)))}
            assert diffs['B_relative_L2']<1e-10 and diffs['gradient_relative_L2']<1e-8,diffs
            b.phi.Save(str(b.out/'candidate.sol'));np.savez_compressed(b.out/'candidate_data.npz',coeff=state,gradient=ggpu)
            result={'utc':utc(),'complete':True,'DOF':b.fes.ndof,'threads':args.threads,'forward':forward,'gradient':grad,'differences_vs_CPU8':diffs,'forward_plus_gradient_s':forward['wall_s']+grad['wall_s'],'GPU':b.bridge.cuda.info,'GPU_matrix_updates':b.bridge.records,'GPU_Mult_calls':b.bridge.host.calls,'GPU_Mult_transfer_kernel_s':b.bridge.host.wall_s,'memory':close(b),'module_entry_total_s':time.perf_counter()-ENTRY,'scope':'Same saved baseline phi -> identical nearby angle vector. Includes all CUDA context/JIT/CSR exports/matrix and vector transfers inside forward+gradient timings. All other FEM work remains CPU. Setup/source verification and final output included only in module total.'}
            dump(b.out/'result.json',result);b.emit('hybrid_full_complete',forward_s=forward['wall_s'],gradient_s=grad['wall_s'],differences=diffs)
    except BaseException as e:
        dump(b.out/'failure.json',{'utc':utc(),'error':repr(e)});(b.out/'failure.log').write_text(traceback.format_exc());raise
    finally:
        if b.bridge:b.bridge.cuda.close()
        stop.set();wt.join()
        if not b.stop.is_set():close(b)
if __name__=='__main__':main()
