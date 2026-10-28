"""Own-process wall/RAM guard and atomic job outcome, no external operations."""
import subprocess,sys,time,json,os,argparse,datetime
from pathlib import Path
import psutil
R=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('phase');p.add_argument('--label',default='base');p.add_argument('--threads',type=int,default=8);p.add_argument('--timeout',type=int,default=1800);a=p.parse_args()
tag=a.phase+'_'+a.label;state=R/'logs'/f'{tag}_job.json';log=R/'logs'/f'{tag}.log';started=time.time();peak=0
def write(d):
 t=state.with_suffix('.pending');t.write_text(json.dumps(d,indent=2),encoding='utf8');os.replace(t,state)
with log.open('w',encoding='utf8') as f:
 child=subprocess.Popen([sys.executable,'-B',str(R/'runner.py'),a.phase,'--label',a.label,'--threads',str(a.threads)],cwd=R,stdout=f,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 proc=psutil.Process(child.pid);reason=None
 while child.poll() is None:
  try:
   family=[proc]+proc.children(recursive=True);rss=sum(q.memory_info().rss for q in family if q.is_running());peak=max(peak,rss)
   reason='wall timeout' if time.time()-started>a.timeout else 'memory ceiling28GiB' if rss>28*2**30 else None
   write(dict(status='running',pid=child.pid,phase=a.phase,label=a.label,threads=a.threads,elapsed_s=time.time()-started,peak_RSS_GiB=peak/2**30,updated_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
   if reason:
    for q in reversed(family):
     try:q.terminate()
     except psutil.NoSuchProcess:pass
    child.wait(timeout=15);break
  except psutil.NoSuchProcess:break
  time.sleep(3)
 code=child.wait();out=dict(status='completed' if code==0 else 'failed',exit_code=code,reason=reason,phase=a.phase,label=a.label,threads=a.threads,started_utc=datetime.datetime.fromtimestamp(started,datetime.timezone.utc).isoformat(),ended_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),elapsed_s=time.time()-started,peak_RSS_GiB=peak/2**30,log=str(log));write(out);print(json.dumps(out),flush=True)
sys.exit(code)
