import json,platform,sys
from pathlib import Path
import ngsolve,netgen,numpy,scipy.linalg
from threadpoolctl import threadpool_info
B=Path(__file__).resolve().parent
libraries=sorted({line.split()[-1] for line in Path('/proc/self/maps').read_text().splitlines()
                  if len(line.split())>=6 and '.so' in line.split()[-1]})
assert not any('/home/ec2-user/anaconda3/' in p for p in libraries)
assert not any('mkl' in p.lower() for p in libraries)
assert all(p['num_threads']==1 for p in threadpool_info() if p['user_api']=='blas')
r={'passed':True,'Python':sys.version,'glibc':platform.libc_ver(),'NGSolve':ngsolve.__version__,
   'Netgen_reported_version':netgen.__version__,'shared_libraries':libraries,'threadpools':threadpool_info(),
   'legacy_Anaconda_linked':False,'MKL_linked':False}
(B/'results/runtime_linkage.json').write_text(json.dumps(r,indent=2)+'\n')
print(json.dumps({'passed':True,'libraries':len(libraries),'legacy_Anaconda_linked':False,'MKL_linked':False}))
