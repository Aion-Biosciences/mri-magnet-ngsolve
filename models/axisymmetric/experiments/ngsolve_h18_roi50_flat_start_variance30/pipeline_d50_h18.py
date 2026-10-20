"""Join only this task's optimizer, then run verification sequentially."""
from pathlib import Path
import ctypes,json,os,subprocess,sys,time
from datetime import datetime,timezone
ROOT=Path(r'C:\dev\ngsolve_h18_roi50_flat_start_variance30')
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def main():
    env=os.environ.copy();env.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
    resource=load(ROOT/'verification/resource_execution.json');pid=resource['pid']
    k=ctypes.windll.kernel32;k.OpenProcess.argtypes=[ctypes.c_uint32,ctypes.c_int,ctypes.c_uint32];k.OpenProcess.restype=ctypes.c_void_p
    k.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_uint32];k.WaitForSingleObject.restype=ctypes.c_uint32;k.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=k.OpenProcess(0x100000,False,pid)
    if handle:
        try:
            while k.WaitForSingleObject(handle,5000)==258:pass
        finally:k.CloseHandle(handle)
    summary=load(ROOT/'study/optimization_summary.json');assert summary['optimizer_success']
    record={'joined_only_own_optimizer_pid':pid,'sequential':True,'start_utc':datetime.now(timezone.utc).isoformat(),'steps':[]}
    for script in ['validate_d50_h18.py','finalize_d50_h18.py','report_d50_h18.py']:
        ts=time.perf_counter();name=script[:-3]
        with (ROOT/'logs'/f'{name}.log').open('w',encoding='utf-8') as log:
            r=subprocess.run([sys.executable,'-u',script],cwd=ROOT,env=env,creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS,stdout=log,stderr=subprocess.STDOUT)
        record['steps'].append({'script':script,'returncode':r.returncode,'wall_s':time.perf_counter()-ts});(ROOT/'study/pipeline_execution.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
        print('STEP',script,r.returncode,flush=True)
        if r.returncode:sys.exit(r.returncode)
    print('READY FOR ACTUAL PIXEL INSPECTION',flush=True)
if __name__=='__main__':main()
