"""Read-only process inventory for this run; never stop a process."""
import argparse,json,os,sys
from pathlib import Path
from datetime import datetime,timezone
import psutil
p=argparse.ArgumentParser();p.add_argument('--name',required=True);a=p.parse_args()
R=Path(__file__).resolve().parents[1]/'runs'/a.name
self=psutil.Process();exclude={os.getpid(),*[q.pid for q in self.parents()]}
found=[]
for q in psutil.process_iter(['pid','name','cmdline']):
 if q.pid in exclude:continue
 args=q.info['cmdline'] or [];cmd=' '.join(args)
 if a.name in cmd or 'segmented5_depth80_z40_design/' in cmd:
  found.append(dict(pid=q.pid,name=q.info['name'],command=cmd))
result=dict(utc=datetime.now(timezone.utc).isoformat(),run=a.name,active_matching_processes=found,
 active_lock_present=(R/'ACTIVE.lock').exists(),all_execution_jobs_finished=not found and not (R/'ACTIVE.lock').exists(),
 inspector_and_ancestors_excluded=True,processes_stopped=0)
(R/'validation/job_completion.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result));assert result['all_execution_jobs_finished']
