from pathlib import Path
import subprocess,sys,os,json,time,datetime,psutil
R=Path(__file__).resolve().parent;state=R/'logs/initial_job.json';log=R/'logs/initial_field.log'
assert not state.exists(),'Check existing job before relaunch'
def save(obj):
 p=state.with_suffix('.pending');p.write_text(json.dumps(obj,indent=2));os.replace(p,state)
started=time.time();peak=0;reason=None
with log.open('w',encoding='utf8') as f:
 p=subprocess.Popen([sys.executable,'-B',str(R/'run_initial_field.py')],cwd=R,stdout=f,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 proc=psutil.Process(p.pid)
 while p.poll() is None:
  try:
   family=[proc]+proc.children(recursive=True);rss=sum(q.memory_info().rss for q in family if q.is_running());peak=max(peak,rss)
   reason='1800s timeout' if time.time()-started>1800 else '28GiB memory guard' if rss>28*2**30 else None
   save({'status':'running','pid':p.pid,'elapsed_s':time.time()-started,'peak_RSS_GiB':peak/2**30,'updated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()})
   if reason:
    for q in reversed(family):
     try:q.terminate()
     except psutil.NoSuchProcess:pass
    p.wait(timeout=15);break
  except psutil.NoSuchProcess:break
  time.sleep(3)
 code=p.wait()
out={'status':'completed' if code==0 else 'failed','pid':p.pid,'exit_code':code,'reason':reason,'started_utc':datetime.datetime.fromtimestamp(started,datetime.timezone.utc).isoformat(),'ended_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'wall_s':time.time()-started,'peak_RSS_GiB':peak/2**30};save(out);print(json.dumps(out),flush=True);sys.exit(code)
