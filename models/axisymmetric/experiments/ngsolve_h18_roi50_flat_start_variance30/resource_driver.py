import axisym,ctypes,os,json,run_d50_h18
from pathlib import Path
from datetime import datetime,timezone
k=ctypes.windll.kernel32
k.GetCurrentProcess.restype=ctypes.c_void_p
k.GetPriorityClass.argtypes=[ctypes.c_void_p]
k.GetPriorityClass.restype=ctypes.c_uint32
k.SetPriorityClass.argtypes=[ctypes.c_void_p,ctypes.c_uint32]
assert k.SetPriorityClass(k.GetCurrentProcess(),0x4000)
data={'pid':os.getpid(),'priority_class':int(k.GetPriorityClass(k.GetCurrentProcess())),'NGSolve_threads':1,'BLAS_env':{x:os.environ.get(x) for x in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS']},'max_concurrent_solver_workers':1,'utc':datetime.now(timezone.utc).isoformat()}
assert data['priority_class']==0x4000
(Path(__file__).parent/'verification/resource_execution.json').write_text(json.dumps(data,indent=2))
run_d50_h18.main()
