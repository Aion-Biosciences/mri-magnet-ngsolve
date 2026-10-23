"""Read-only process/host/GPU resource observer; stops with target PID."""
import argparse,json,time,subprocess
from pathlib import Path
from datetime import datetime,timezone
import psutil
ap=argparse.ArgumentParser();ap.add_argument('--pid',type=int,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
p=psutil.Process(a.pid);p.cpu_percent();psutil.cpu_percent()
with a.out.open('x') as f:
    while p.is_running():
        try:
            m=p.memory_info();c=p.cpu_times();g=subprocess.run(['nvidia-smi','--query-gpu=utilization.gpu,utilization.memory,memory.used,power.draw','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5,creationflags=subprocess.CREATE_NO_WINDOW)
            row={'utc':datetime.now(timezone.utc).isoformat(),'pid':p.pid,'CPU_percent_one_core100':p.cpu_percent(),'host_CPU_percent':psutil.cpu_percent(),'CPU_seconds':c.user+c.system,'RSS':m.rss,'private':m.private,'host_available_RAM':psutil.virtual_memory().available,'GPU_util_memory_power':g.stdout.strip(),'GPU_query_returncode':g.returncode}
            f.write(json.dumps(row)+'\n');f.flush();time.sleep(1)
        except (psutil.NoSuchProcess,psutil.AccessDenied):break
