"""Isolated FP64 CUDA CSR operator using existing Driver/NVRTC DLLs.

No NGSolve CUDA backend, installation, emulation or persistent settings change.
The caller owns CPU matrix assembly/preconditioning. Arrays use int32 CSR.
"""
import ctypes as c
import os,time,json
from pathlib import Path
import numpy as np

KERNEL=r'''
extern "C" __global__ void csr64(int n,const int* row,const int* col,
 const double* a,const double* x,double* y) {
 int r=(blockIdx.x*blockDim.x+threadIdx.x)/32;
 int lane=threadIdx.x%32;
 if(r<n) {
  double s=0.;
  for(int j=row[r]+lane;j<row[r+1];j+=32) s+=a[j]*x[col[j]];
  for(int d=16;d>0;d>>=1) s+=__shfl_down_sync(0xffffffff,s,d);
  if(lane==0)y[r]=s;
 }
}
'''

class CUDA:
    def __init__(self):
        t=time.perf_counter();self.ptrs=[];self.closed=False
        self.dll_dir=os.add_dll_directory(r'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.2\bin\x64')
        self.d=c.WinDLL('nvcuda.dll');self.n=c.CDLL('nvrtc64_130_0.dll')
        self.bind(self.d,'cuInit',[c.c_uint]);self.call('cuInit',0)
        self.bind(self.d,'cuDeviceGet',[c.POINTER(c.c_int),c.c_int]);dev=c.c_int();self.call('cuDeviceGet',c.byref(dev),0);self.dev=dev
        self.bind(self.d,'cuDeviceGetName',[c.c_char_p,c.c_int,c.c_int]);name=c.create_string_buffer(256);self.call('cuDeviceGetName',name,256,dev)
        self.bind(self.d,'cuDeviceGetAttribute',[c.POINTER(c.c_int),c.c_int,c.c_int]);major=c.c_int();minor=c.c_int()
        self.call('cuDeviceGetAttribute',c.byref(major),75,dev);self.call('cuDeviceGetAttribute',c.byref(minor),76,dev)
        self.info={'device':name.value.decode(),'compute_capability':[major.value,minor.value],'real_GPU':True,'FP64':True}
        self.bind(self.d,'cuDevicePrimaryCtxRetain',[c.POINTER(c.c_void_p),c.c_int]);self.ctx=c.c_void_p();self.call('cuDevicePrimaryCtxRetain',c.byref(self.ctx),dev)
        self.bind(self.d,'cuCtxSetCurrent',[c.c_void_p]);self.call('cuCtxSetCurrent',self.ctx)
        self.bind(self.d,'cuCtxSynchronize',[])
        self.bind(self.d,'cuMemAlloc_v2',[c.POINTER(c.c_uint64),c.c_size_t])
        self.bind(self.d,'cuMemFree_v2',[c.c_uint64])
        self.bind(self.d,'cuMemcpyHtoD_v2',[c.c_uint64,c.c_void_p,c.c_size_t]);self.bind(self.d,'cuMemcpyDtoH_v2',[c.c_void_p,c.c_uint64,c.c_size_t])
        self.bind(self.d,'cuModuleLoadData',[c.POINTER(c.c_void_p),c.c_void_p]);self.bind(self.d,'cuModuleGetFunction',[c.POINTER(c.c_void_p),c.c_void_p,c.c_char_p])
        self.bind(self.d,'cuLaunchKernel',[c.c_void_p,*([c.c_uint]*7),c.c_void_p,c.POINTER(c.c_void_p),c.c_void_p])
        self.bind(self.d,'cuModuleUnload',[c.c_void_p]);self.bind(self.d,'cuDevicePrimaryCtxRelease_v2',[c.c_int])
        self.bind(self.n,'nvrtcCreateProgram',[c.POINTER(c.c_void_p),c.c_char_p,c.c_char_p,c.c_int,c.c_void_p,c.c_void_p])
        self.bind(self.n,'nvrtcCompileProgram',[c.c_void_p,c.c_int,c.POINTER(c.c_char_p)])
        for n in ['nvrtcGetPTXSize','nvrtcGetProgramLogSize']:self.bind(self.n,n,[c.c_void_p,c.POINTER(c.c_size_t)])
        for n in ['nvrtcGetPTX','nvrtcGetProgramLog']:self.bind(self.n,n,[c.c_void_p,c.c_void_p])
        self.bind(self.n,'nvrtcDestroyProgram',[c.POINTER(c.c_void_p)])
        a=c.c_int();b=c.c_int();self.bind(self.n,'nvrtcVersion',[c.POINTER(c.c_int),c.POINTER(c.c_int)]);self.nc('nvrtcVersion',c.byref(a),c.byref(b));self.info['NVRTC_version']=[a.value,b.value]
        self.info['context_and_DLL_s']=time.perf_counter()-t;t=time.perf_counter()
        program=c.c_void_p();self.nc('nvrtcCreateProgram',c.byref(program),KERNEL.encode(),b'csr64.cu',0,None,None)
        opts=(c.c_char_p*2)(f'--gpu-architecture=compute_{major.value}{minor.value}'.encode(),b'--std=c++14')
        rc=self.n.nvrtcCompileProgram(program,2,opts)
        loglen=c.c_size_t();self.nc('nvrtcGetProgramLogSize',program,c.byref(loglen));log=c.create_string_buffer(loglen.value);self.nc('nvrtcGetProgramLog',program,log)
        self.info['compile_log']=log.value.decode();assert rc==0,(rc,self.info['compile_log'])
        sz=c.c_size_t();self.nc('nvrtcGetPTXSize',program,c.byref(sz));ptx=c.create_string_buffer(sz.value);self.nc('nvrtcGetPTX',program,ptx);self.nc('nvrtcDestroyProgram',c.byref(program))
        self.mod=c.c_void_p();self.call('cuModuleLoadData',c.byref(self.mod),ptx);self.fn=c.c_void_p();self.call('cuModuleGetFunction',c.byref(self.fn),self.mod,b'csr64')
        self.info['NVRTC_and_driver_JIT_s']=time.perf_counter()-t
    @staticmethod
    def bind(d,n,args):
        f=getattr(d,n);f.argtypes=args;f.restype=c.c_int
    def call(self,n,*args):
        rc=getattr(self.d,n)(*args)
        if rc:raise RuntimeError(f'{n}: CUDA error {rc}')
    def nc(self,n,*args):
        rc=getattr(self.n,n)(*args)
        if rc:raise RuntimeError(f'{n}: NVRTC error {rc}')
    def alloc(self,n):
        p=c.c_uint64();self.call('cuMemAlloc_v2',c.byref(p),n);self.ptrs.append(p);return p
    def upload(self,a):
        a=np.ascontiguousarray(a);p=self.alloc(a.nbytes);self.call('cuMemcpyHtoD_v2',p,a.ctypes.data,a.nbytes);return p
    def set_matrix(self,A):
        t=time.perf_counter();self.A=A;self.nrow=A.shape[0];assert A.shape[0]==A.shape[1] and A.nnz<2**31
        self.row=self.upload(A.indptr.astype(np.int32));self.col=self.upload(A.indices.astype(np.int32));self.val=self.upload(A.data.astype(np.float64));self.x=self.alloc(8*self.nrow);self.y=self.alloc(8*self.nrow)
        self.info['matrix_allocate_HtoD_s']=time.perf_counter()-t;self.info['GPU_allocated_bytes']=sum([A.indptr.size*4,A.indices.size*4,A.data.size*8,16*self.nrow])
        self.args=[c.c_int(self.nrow),self.row,self.col,self.val,self.x,self.y]
        self.argptr=(c.c_void_p*len(self.args))(*[c.cast(c.pointer(a),c.c_void_p) for a in self.args])
    def launch(self):self.call('cuLaunchKernel',self.fn,(self.nrow+7)//8,1,1,256,1,1,0,None,self.argptr,None)
    def apply(self,x):
        a=np.ascontiguousarray(x,dtype=np.float64);out=np.empty_like(a)
        self.call('cuMemcpyHtoD_v2',self.x,a.ctypes.data,a.nbytes);self.launch();self.call('cuMemcpyDtoH_v2',out.ctypes.data,self.y,out.nbytes);return out
    def bench(self,x,reps=30):
        ref=self.A@x;out=self.apply(x);err=float(np.linalg.norm(out-ref)/np.linalg.norm(ref));assert err<1e-12
        ts=[]
        for _ in range(reps):t=time.perf_counter();self.apply(x);ts.append(time.perf_counter()-t)
        self.call('cuCtxSynchronize');t=time.perf_counter()
        for _ in range(reps):self.launch()
        self.call('cuCtxSynchronize');resident=(time.perf_counter()-t)/reps
        return {**self.info,'relative_error':err,'max_absolute_error':float(np.max(abs(out-ref))),'resident_kernel_host_launch_s':resident,'HtoD_kernel_DtoH_median_s':float(np.median(ts)),'warmups':1,'repetitions':reps}
    def close(self):
        if self.closed:return
        for p in self.ptrs:self.call('cuMemFree_v2',p)
        self.call('cuModuleUnload',self.mod);self.call('cuDevicePrimaryCtxRelease_v2',self.dev);self.dll_dir.close();self.closed=True

if __name__=='__main__':
    from scipy.sparse import diags
    g=CUDA()
    try:
        g.set_matrix(diags([-np.ones(4095),np.full(4096,3.),-np.ones(4095)],[-1,0,1],format='csr'))
        print(json.dumps(g.bench(np.linspace(.1,1.,4096)),indent=2))
    finally:g.close()
