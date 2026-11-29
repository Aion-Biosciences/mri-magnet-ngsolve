"""Tiny complex non-Hermitian cuDSS capability probe; no FEM solve."""
import ctypes as ct
import json
import os
from pathlib import Path
import time
import numpy as np
from scipy.sparse import csr_matrix

os.environ['CUDSS_JIT_CACHE_DIR'] = str(Path(__file__).parent/'jit_cache')
Path(os.environ['CUDSS_JIT_CACHE_DIR']).mkdir(exist_ok=True)
runtime=ct.CDLL('libcudart.so.12')
dss=ct.CDLL('/home/yashiro/.local/share/ngsolve-fast-deps/setup_accel_20261030_v1/nvidia/cu12/lib/libcudss.so.1')
P=ct.c_void_p; I=ct.c_int; L=ct.c_int64; Z=ct.c_size_t
def bind(lib,name,args):
    f=getattr(lib,name);f.argtypes=args;f.restype=I;return f
malloc=bind(runtime,'cudaMalloc',[ct.POINTER(P),Z])
free=bind(runtime,'cudaFree',[P])
copy=bind(runtime,'cudaMemcpy',[P,P,Z,I])
sync=bind(runtime,'cudaDeviceSynchronize',[])
create=bind(dss,'cudssCreate',[ct.POINTER(P)])
destroy=bind(dss,'cudssDestroy',[P])
config_create=bind(dss,'cudssConfigCreate',[ct.POINTER(P)])
config_destroy=bind(dss,'cudssConfigDestroy',[P])
config_set=bind(dss,'cudssConfigSet',[P,I,P,Z])
data_create=bind(dss,'cudssDataCreate',[P,ct.POINTER(P)])
data_destroy=bind(dss,'cudssDataDestroy',[P,P])
data_get=bind(dss,'cudssDataGet',[P,P,I,P,Z,ct.POINTER(Z)])
csr_create=bind(dss,'cudssMatrixCreateCsr',[ct.POINTER(P),L,L,L,P,P,P,P,I,I,I,I,I,I])
dn_create=bind(dss,'cudssMatrixCreateDn',[ct.POINTER(P),L,L,L,P,I,I])
matrix_destroy=bind(dss,'cudssMatrixDestroy',[P])
execute=bind(dss,'cudssExecute',[P,I,P,P,P,P,P])
def check(code):
    if code:raise RuntimeError('CUDA/cuDSS status '+str(code))
buffers=[];objects=[]
def upload(a):
    p=P();check(malloc(ct.byref(p),a.nbytes));buffers.append(p)
    check(copy(p,P(a.ctypes.data),a.nbytes,1));return p
matrix=np.array([[6+2j,1-3j,0,2j],[2+1j,9-1j,4+2j,0],[0,2-1j,7+5j,1],[1+2j,0,3j,8-3j]],complex)
a=csr_matrix(matrix)
rhs=np.array([1+2j,3-1j,-2j,4+5j],complex)
expected=np.linalg.solve(matrix,rhs)
h=P();c=P();d=P();aa=P();xx=P();bb=P()
started=time.perf_counter()
check(create(ct.byref(h)));check(config_create(ct.byref(c)));check(data_create(h,ct.byref(d)))
for key,value,kind in [(11,0,I),(15,0,I),(26,0,I),(28,0,I),(14,1,I),(5,2,I),(9,0.,ct.c_double)]:
    v=kind(value);check(config_set(c,key,ct.byref(v),ct.sizeof(v)))
rp=upload(a.indptr.astype(np.int32));cp=upload(a.indices.astype(np.int32));vp=upload(a.data)
bp=upload(rhs);hostx=np.zeros_like(rhs);xp=upload(hostx)
check(csr_create(ct.byref(aa),4,4,a.nnz,rp,None,cp,vp,10,10,5,0,0,0))
check(dn_create(ct.byref(xx),4,1,4,xp,5,0));check(dn_create(ct.byref(bb),4,1,4,bp,5,0))
timings={}
for phase,label in [(3,'analysis'),(4,'factorization'),(1008,'solve')]:
    t=time.perf_counter();check(execute(h,phase,c,d,aa,xx,bb));check(sync())
    timings[label]=time.perf_counter()-t
    info=I();sz=Z();check(data_get(h,d,0,ct.byref(info),ct.sizeof(info),ct.byref(sz)))
    if info.value:raise RuntimeError('cuDSS info '+str(info.value))
check(copy(P(hostx.ctypes.data),xp,hostx.nbytes,2))
record=dict(device='RTX5090',precision='complex128',matrix_type='GENERAL',shape=list(matrix.shape),
    relative_residual=float(np.linalg.norm(matrix@hostx-rhs)/np.linalg.norm(rhs)),
    solution_relative_difference=float(np.linalg.norm(hostx-expected)/np.linalg.norm(expected)),
    timings=timings,total_seconds=time.perf_counter()-started)
print(json.dumps(record,indent=2))
(Path(__file__).parent/'capability.json').write_text(json.dumps(record,indent=2))
for p in [aa,xx,bb]:check(matrix_destroy(p))
check(data_destroy(h,d));check(config_destroy(c));check(destroy(h))
for p in buffers:check(free(p))
assert record['relative_residual']<1e-12
