"""Read-only local hardware, installed package and active backend inspection."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import sys,json,platform,subprocess,importlib.metadata,warnings,winreg
from pathlib import Path
from datetime import datetime,timezone
import psutil
import ngsolve as ng
import netgen.config as nc
ROOT=Path(__file__).resolve().parents[1]

def command(args):
    p=subprocess.run(args,capture_output=True,text=True)
    return {'command':args,'returncode':p.returncode,'stdout':p.stdout.strip(),'stderr':p.stderr.strip()}

def main():
    data={'checked_utc':datetime.now(timezone.utc).isoformat(),'python':sys.version,'executable':sys.executable,'platform_API':platform.platform(),'logical_cpus':psutil.cpu_count(),'physical_cpus':psutil.cpu_count(logical=False),'memory':psutil.virtual_memory()._asdict(),'packages':{}}
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:data['CPU_name']=winreg.QueryValueEx(key,'ProcessorNameString')[0]
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\Microsoft\Windows NT\CurrentVersion') as key:
        data['Windows_registry']={x:winreg.QueryValueEx(key,x)[0] for x in ['ProductName','DisplayVersion','CurrentBuildNumber','EditionID']}
    for package in ['ngsolve','netgen-mesher','numpy','scipy','psutil','threadpoolctl','mpi4py','petsc4py','ngsPETSc','cupy','cupy-cuda12x','cupy-cuda13x','torch','jax','jaxlib','numba','pymumps']:
        try:data['packages'][package]=importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:data['packages'][package]=None
    data['ngsolve_config']={k:getattr(ng.config,k) for k in dir(ng.config) if k.startswith('USE_') or k in ['NGSOLVE_VERSION_GIT','CMAKE_CUDA_COMPILER','NGSOLVE_COMPILE_DEFINITIONS']}
    data['netgen_config']={k:getattr(nc,k) for k in ['USE_MPI','USE_MPI4PY','NG_COMPILE_FLAGS']}
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        try:
            import ngsolve.gpu as gpu
            data['gpu_import']={'success':True,'backend':gpu.backend,'HasGPUDevice':gpu.HasGPUDevice(),'device':str(gpu.GetGPUDevice()),'warning':'HasGPUDevice is true for host-reference device and alone is not evidence of CUDA execution'}
        except Exception as exc:data['gpu_import']={'success':False,'type':type(exc).__name__,'error':str(exc)}
        data['gpu_import']['warnings']=[str(x.message) for x in caught]
    data['nvidia_smi']=command([r'C:\WINDOWS\system32\nvidia-smi.exe','--query-gpu=name,driver_version,memory.total,compute_cap','--format=csv,noheader'])
    data['nvcc']=command([r'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.2\bin\nvcc.exe','--version'])
    data['numpy_config']=__import__('numpy').show_config(mode='dicts')
    data['changes']={'installations':0,'auth_changes':0,'cloud_instances':0,'file_transfers':0,'git_pushes':0}
    (ROOT/'results/environment.json').write_text(json.dumps(data,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf-8')
    print(json.dumps({k:data[k] for k in ['CPU_name','Windows_registry','logical_cpus','physical_cpus','gpu_import','netgen_config']},ensure_ascii=True))

if __name__=='__main__':main()
