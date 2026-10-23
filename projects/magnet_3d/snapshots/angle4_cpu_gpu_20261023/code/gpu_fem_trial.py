"""Actual saved nonlinear-FEM tangent on CUDA; CPU BDDC remains on host.

GPU SpMV and hybrid CG only: no claim of GPU FE assembly/shape derivatives.
"""
import os,time
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import argparse,json,traceback,subprocess,threading
import numpy as np
from scipy.sparse import csr_matrix,diags
import ngsolve as ng
from ngsolve.krylovspace import CGSolver
from benchmark import Benchmark,ROOT,dump,utc
from cuda_native import CUDA

class GPUHostMatrix(ng.BaseMatrix):
    def __init__(self,cuda,template):
        super().__init__();self.cuda=cuda;self.template=template;self.calls=0;self.wall_s=0.
    def Height(self):return len(self.template)
    def Width(self):return len(self.template)
    def CreateRowVector(self):return self.template.CreateVector()
    def CreateColVector(self):return self.template.CreateVector()
    def Mult(self,x,y):
        t=time.perf_counter();y.FV().NumPy()[:]=self.cuda.apply(x.FV().NumPy());self.calls+=1;self.wall_s+=time.perf_counter()-t

def GPUutil():
    p=subprocess.run(['nvidia-smi','--query-gpu=name,utilization.gpu,utilization.memory,memory.used,power.draw','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5,creationflags=subprocess.CREATE_NO_WINDOW)
    return {'utc':utc(),'value':p.stdout.strip(),'returncode':p.returncode}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--tag',required=True);ap.add_argument('--model',default='depth60_coarse_p2');ap.add_argument('--threads',type=int,default=8);ap.add_argument('--shape-gradient-reference');args=ap.parse_args();args.mode='GPU_tangent'
    ng.SetNumThreads(args.threads);b=Benchmark(args);cuda=None;start=time.perf_counter();gpusamples=[];gstop=threading.Event()
    def watchgpu():
        while not gstop.is_set():
            try:
                gpusamples.append(GPUutil());dump(b.out/'GPU_samples.json',gpusamples)
            except Exception as exc:gpusamples.append({'error':repr(exc)})
            if gstop.wait(1):break
    watcher=threading.Thread(target=watchgpu,daemon=True);watcher.start()
    try:
        with ng.TaskManager():
            b.setup();b.make_roi();form=b.form('split');pre=ng.Preconditioner(form,'bddc')
            t=time.perf_counter();form.AssembleLinearization(b.phi.vec);assembly=time.perf_counter()-t
            r=b.phi.vec.CreateVector();r.FV().NumPy()[:]=b.objective_gradient(b.base)[1];r.FV().NumPy()[~b.free]=0
            t=time.perf_counter();cg=CGSolver(form.mat,pre=pre.mat,tol=1e-12,maxiter=900,printrates=False);lam=cg.Solve(r);cpu_s=time.perf_counter()-t
            result={'DOF':b.fes.ndof,'order':b.model['order'],'threads':args.threads,'state':'saved independently converged cold solution; no forward solve in this trial','CPU_tangent_plus_BDDC_s':assembly,'CPU_adjoint_CG_s':cpu_s,'CPU_CG_iterations':cg.iterations}
            b.emit('CPU_reference_ready',**result)
            t=time.perf_counter();vals,cols,rows=form.mat.CSR();A=csr_matrix((np.array(vals),np.array(cols),np.array(rows)),shape=(b.fes.ndof,b.fes.ndof))
            x=np.random.default_rng(182).normal(size=b.fes.ndof);x[~b.free]=0;v=r.CreateVector();v.FV().NumPy()[:]=x;y=r.CreateVector();y.data=form.mat*v;native=y.FV().NumPy().copy()
            err=np.linalg.norm(A@x-native)/np.linalg.norm(native);storage='full CSR'
            if err>1e-12:
                A=A+A.T-diags(A.diagonal());storage='symmetric triangular expanded to full CSR'
            err=float(np.linalg.norm(A@x-native)/np.linalg.norm(native));assert err<1e-12,err
            result.update(CSR_extraction_expansion_s=time.perf_counter()-t,CSR_nnz=A.nnz,CSR_bytes=A.data.nbytes+A.indices.nbytes+A.indptr.nbytes,CSR_storage=storage,CSR_vs_NGSolve_action_error=err)
            cuda=CUDA();cuda.set_matrix(A);result['GPU_operator']=cuda.bench(x,30)
            # Same vector, resident CPU data, each with one warmup and 30 repetitions.
            native_samples=[];y.data=form.mat*v
            for _ in range(30):t=time.perf_counter();y.data=form.mat*v;native_samples.append(time.perf_counter()-t)
            result['CPU_SpMV_median_s']=float(np.median(native_samples));result['CPU_SpMV_samples_s']=native_samples
            hostGPU=GPUHostMatrix(cuda,r);t=time.perf_counter();gpuCG=CGSolver(hostGPU,pre=pre.mat,tol=1e-12,maxiter=900,printrates=False);glam=gpuCG.Solve(r);hybrid_s=time.perf_counter()-t
            residual=r.CreateVector();residual.data=form.mat*glam-r
            lrel=float(np.linalg.norm(residual.FV().NumPy()[b.free])/np.linalg.norm(r.FV().NumPy()[b.free]));diff=float(np.linalg.norm(glam.FV().NumPy()-lam.FV().NumPy())/np.linalg.norm(lam.FV().NumPy()))
            assert lrel<1e-8 and diff<1e-8,(lrel,diff)
            result.update(hybrid_GPU_SpMV_CPU_BDDC_CG_s=hybrid_s,hybrid_CG_iterations=gpuCG.iterations,hybrid_Mult_calls=hostGPU.calls,hybrid_Mult_including_transfers_s=hostGPU.wall_s,hybrid_relative_residual=lrel,hybrid_adjoint_relative_difference=diff)
            if args.shape_gradient_reference:
                d=np.load(ROOT/'results'/args.shape_gradient_reference/'adjoint_and_residual_derivatives.npz')['derivatives']
                gcpu=-d@lam.FV().NumPy();ggpu=-d@glam.FV().NumPy()
                result['four_angle_gradient']={'CPU':gcpu.tolist(),'GPU_hybrid':ggpu.tolist(),'max_absolute_difference':float(np.max(abs(gcpu-ggpu))),'relative_vector_difference':float(np.linalg.norm(gcpu-ggpu)/np.linalg.norm(gcpu))}
            result['linear_trial_total_s']=time.perf_counter()-start
            result['hybrid_adjoint_first_use_s']=sum([hybrid_s,result['CSR_extraction_expansion_s'],cuda.info['context_and_DLL_s'],cuda.info['NVRTC_and_driver_JIT_s'],cuda.info['matrix_allocate_HtoD_s']])
            result['scope']='CPU assembly/BDDC, GPU FP64 CSR action only. Hybrid CG moves two vectors per multiply. First-use adds CSR export, CUDA context/JIT and matrix upload. No GPU nonlinear residual, element assembly or shape derivatives.'
            result['complete']=True;result['utc']=utc();m=b.proc.memory_info();result['memory']={'peak_RSS_bytes':m.peak_wset,'peak_private_bytes':m.peak_pagefile};dump(b.out/'result.json',result);b.emit('GPU_FEM_trial_complete',CPU_CG_s=cpu_s,hybrid_CG_s=hybrid_s,relative_difference=diff,GPU_operator=result['GPU_operator'])
    except BaseException as exc:
        dump(b.out/'failure.json',{'utc':utc(),'error':repr(exc)});(b.out/'failure.log').write_text(traceback.format_exc());raise
    finally:
        if cuda:cuda.close()
        gstop.set();watcher.join();b.stop.set();b.watchthread.join()
if __name__=='__main__':main()
