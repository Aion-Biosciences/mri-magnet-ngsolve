import os,sys,json,time,subprocess,datetime,signal
from pathlib import Path
import psutil
R=Path(__file__).resolve().parent;depth=sys.argv[1];phase=sys.argv[2];D=R/f'depth{depth}';D.mkdir(exist_ok=True)
for n in ['results','logs','tmp','cache']:(D/n).mkdir(exist_ok=True)
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
env=dict(os.environ);env.update(TMPDIR=str(D/'tmp'),XDG_CACHE_HOME=str(D/'cache'),PYTHONDONTWRITEBYTECODE='1')
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:env[k]='1'
started=time.monotonic();began=utc();peak=0;record=D/f'results/job_{phase}.json'
with (D/f'logs/{phase}.log').open('x') as f:
 p=subprocess.Popen([sys.executable,'-u','-B',str(R/'code/run_depth.py'),depth,phase],cwd=R,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
 status={'depth_mm':int(depth),'phase':phase,'pid':p.pid,'supervisor_pid':os.getpid(),'started_utc':began,'state':'starting'}
 while p.poll() is None:
  try:
   family=[psutil.Process(p.pid)]+psutil.Process(p.pid).children(recursive=True);rss=sum(q.memory_info().rss for q in family if q.is_running());peak=max(peak,rss)
  except psutil.NoSuchProcess:rss=0
  status={'depth_mm':int(depth),'phase':phase,'pid':p.pid,'supervisor_pid':os.getpid(),'started_utc':began,'utc':utc(),'elapsed_s':time.monotonic()-started,'peak_RSS_bytes':peak,'state':'running'}
  tmp=record.with_suffix('.tmp');tmp.write_text(json.dumps(status));os.replace(tmp,record)
  if time.monotonic()-started>14400 or rss>100*2**30 or psutil.virtual_memory().available<32*2**30:
   os.killpg(p.pid,signal.SIGTERM);p.wait(timeout=30);status['guard_reason']='time or memory';break
  time.sleep(3)
 status.update(state='complete' if p.returncode==0 else 'failed',exit_code=p.returncode,finished_utc=utc(),elapsed_s=time.monotonic()-started,peak_RSS_bytes=peak);record.write_text(json.dumps(status,indent=2))
sys.exit(p.returncode or 0)
