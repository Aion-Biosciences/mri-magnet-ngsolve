"""Compatibility summary for existing phase workflow; live truth is .progress JSON."""
from pathlib import Path
import argparse,subprocess,sys,json,datetime,time,os
R=Path(__file__).resolve().parent
def save(p,d):
 t=p.with_suffix('.pending');t.write_text(json.dumps(d,indent=2),encoding='utf8');os.replace(t,p)
p=argparse.ArgumentParser();p.add_argument('phase');p.add_argument('--label',default='base');p.add_argument('--threads',type=int,default=8);p.add_argument('--timeout',type=int,default=1800);a=p.parse_args()
job=R/'logs'/f'{a.phase}_{a.label}_job.json';before=set((R/'.progress').glob('*/status.json'));started=datetime.datetime.now(datetime.timezone.utc).isoformat();clock=time.monotonic()
save(job,dict(status='running',phase=a.phase,label=a.label,threads=a.threads,started_utc=started,live_status_source='.progress/*/status.json',note='Compatibility start/terminal record only; read live heartbeat from .progress'))
code=subprocess.call([sys.executable,'-B',str(R/'run_with_progress.py'),a.phase,'--label',a.label,'--threads',str(a.threads),'--timeout',str(a.timeout)],cwd=R)
after=set((R/'.progress').glob('*/status.json'));new=after-before
assert len(new)==1,(before,after)
path=new.pop();d=json.loads(path.read_text(encoding='utf8'));save(job,dict(status=d['status'],exit_code=code,reason=d['reason'],phase=a.phase,label=a.label,threads=a.threads,started_utc=d['started_utc'],ended_utc=d['finished_utc'],elapsed_s=time.monotonic()-clock,progress_path=str(path),log=str(path.parent/'stdout.log')))
print(json.dumps(dict(phase=a.phase,label=a.label,status=d['status'],exit_code=code,progress_path=str(path))),flush=True);sys.exit(code)
