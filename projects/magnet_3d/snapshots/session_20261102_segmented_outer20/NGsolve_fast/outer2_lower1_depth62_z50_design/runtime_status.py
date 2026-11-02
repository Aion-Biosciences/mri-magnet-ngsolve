"""Read process/GPU state without starting or stopping any computation."""
import json,os,subprocess
import psutil
from datetime import datetime,timezone
self=psutil.Process();exclude={os.getpid(),*[p.pid for p in self.parents()]}
jobs=[]
for p in psutil.process_iter(['name','cmdline']):
 if p.pid in exclude:continue
 cmd=p.info['cmdline'] or []
 if 'python' in (p.info['name'] or '').lower():
  jobs.append(dict(pid=p.pid,name=p.info['name'],workspace_job=any('NGsolve_fast' in s for s in cmd),
   command=cmd if any('NGsolve_fast' in s for s in cmd) else ['unrelated Python process'],cpu_s=sum(p.cpu_times()[:2])))
gpu=subprocess.run(['nvidia-smi','--query-gpu=name,utilization.gpu,memory.used,memory.total','--format=csv,noheader'],capture_output=True,text=True)
print(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(),python_jobs=jobs,gpu=gpu.stdout.strip(),gpu_query_exit=gpu.returncode,
 available_memory_gib=psutil.virtual_memory().available/2**30)))
