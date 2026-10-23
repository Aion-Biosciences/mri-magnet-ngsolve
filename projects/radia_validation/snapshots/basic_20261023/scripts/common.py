import os, pathlib, time, json, traceback, atexit
for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS','NGS_NUM_THREADS'):
    os.environ[k]='1'
os.environ['MKL_THREADING_LAYER']='SEQUENTIAL'
ROOT=pathlib.Path(__file__).resolve().parents[1]
os.environ['MPLCONFIGDIR']=str(ROOT/'mplconfig')
import psutil
PROC=psutil.Process(); PROC.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
START=time.perf_counter()
import numpy as np
import ngsolve as ng
ng.SetNumThreads(1)
import radia as rad
MU0=4e-7*np.pi
def default(v):
    if isinstance(v,np.ndarray):return v.tolist()
    if isinstance(v,np.generic):return v.item()
    if isinstance(v,pathlib.Path):return str(v)
    raise TypeError(type(v).__name__)
def save(name,data,area='results'):
    (ROOT/area/name).write_text(json.dumps(data,indent=2,default=default),encoding='utf-8')
def finish(name,data):
    data['elapsed_s']=time.perf_counter()-START
    data['cpu_s']=sum(PROC.cpu_times()[:2])
    data['memory']=PROC.memory_info()._asdict()
    data['priority']='BELOW_NORMAL'; data['ngsolve_and_blas_threads']=1
    save(name+'.json',data)
    print(json.dumps(data,indent=2,default=default),flush=True)

