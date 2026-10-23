"""Read only environment evidence; no backend execution or configuration changes."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='1'
import json,sys,platform,warnings,importlib.metadata as md,shutil
from pathlib import Path
from datetime import datetime,timezone
import psutil
import ngsolve as ng
import ngsolve.config as nc
import netgen.config as gc
ROOT=Path(__file__).resolve().parents[1]
psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
with warnings.catch_warnings(record=True) as warn:
    warnings.simplefilter('always');import ngsolve.gpu as gpu
data={'utc':datetime.now(timezone.utc).isoformat(),'Python':sys.version,'executable':sys.executable,'OS':platform.platform(),
      'NGSolve':ng.__version__,'NGSolve_git':getattr(nc,'NGSOLVE_VERSION_GIT',None),
      'CUDA_build_enabled':getattr(nc,'USE_CUDA',None),'MPI_build_enabled':getattr(gc,'USE_MPI',None),
      'gpu_backend':gpu.backend,'gpu_import_warnings':[str(w.message) for w in warn],
      'physical_cores':psutil.cpu_count(logical=False),'logical_cores':psutil.cpu_count(),'RAM_total_bytes':psutil.virtual_memory().total,
      'native_JIT':{'wrapper_exists':Path(sys.executable).with_name('ngscxx.bat').is_file(),
                    'expected_vcvars_exists':Path('C:/Program Files/Microsoft Visual Studio/2022/Community/VC/Auxiliary/Build/vcvarsall.bat').exists(),
                    'expected_python_include_exists':Path('C:/Python311/include').exists(),'compiler_executed':False,'realcompile_tested':False},
      'changes':{'installs':0,'cloud_instances':0,'uploads':0,'git_push':0,'persistent_environment_changes':0}}
for p in ['numpy','scipy','ngsolve','netgen-mesher','mpi4py','petsc4py','ngsPETSc']:
    try:data.setdefault('packages',{})[p]=md.version(p)
    except md.PackageNotFoundError:data.setdefault('packages',{})[p]=None
(ROOT/'results/environment.json').write_text(json.dumps(data,indent=2)+'\n')
print(json.dumps(data))
