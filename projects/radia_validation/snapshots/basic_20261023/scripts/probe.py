import os
for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS','NGS_NUM_THREADS'):
    os.environ[k]='1'
os.environ['MKL_THREADING_LAYER']='SEQUENTIAL'
import sys, time, json, traceback, importlib.metadata as im, pathlib
start=time.perf_counter()
root=pathlib.Path(__file__).resolve().parents[1]
import psutil
p=psutil.Process();p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
result={'python':sys.version,'executable':sys.executable,'host':os.environ.get('COMPUTERNAME'),
        'packages':{d.metadata['Name']:d.version for d in im.distributions()}}
try:
    import ngsolve as ng
    ng.SetNumThreads(1)
    import radia as rad
    from radia import vim
    import numpy as np
    from threadpoolctl import threadpool_info
    result['versions']={'radia':rad.__version__,'ngsolve':ng.__version__}
    result['threads']=threadpool_info()
    m=rad.ObjRecMag([0,0,0],[.01,.01,.01],[0,0,1.2/(4e-7*np.pi)])
    result['official_B_T']=np.asarray(rad.Fld(m,'b',[0,0,.02])).tolist()
    result['docs']={s:getattr(rad,s).__doc__ for s in ['ObjRecMag','Fld','TrfRot','TrfTrsl','TrfOrnt','UtiDelAll'] if hasattr(rad,s)}
    result['vim_symbols']=dir(vim)
    result['status']='pass'
    rad.UtiDelAll()
except Exception:
    result['status']='failed';result['error']=traceback.format_exc()
finally:
    result['elapsed_s']=time.perf_counter()-start
    result['memory']=p.memory_info()._asdict()
    (root/'results'/'probe.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2),flush=True)
