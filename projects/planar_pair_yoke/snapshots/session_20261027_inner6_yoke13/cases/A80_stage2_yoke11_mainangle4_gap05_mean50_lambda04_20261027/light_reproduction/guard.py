import os,time,subprocess,json,sys,datetime
from pathlib import Path
import psutil
R=Path(__file__).resolve().parent;name=sys.argv[1];threads=sys.argv[2];timeout=float(sys.argv[3]);args=sys.argv[4:]
for d in ['tmp','cache']:(R/d).mkdir(exist_ok=True)
env=dict(os.environ);env.update(TMPDIR=str(R/'tmp'),TMP=str(R/'tmp'),TEMP=str(R/'tmp'),XDG_CACHE_HOME=str(R/'cache'),MPLCONFIGDIR=str(R/'cache'),NGS_THREADS=threads,PYTHONDONTWRITEBYTECODE='1')
for k in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS']:env[k]='1'
log=R/'logs'/f'{name}.log';record=R/'results'/f'job_{name}.json';start=time.time();peak=0;reason=None
with log.open('x') as f:
 p=subprocess.Popen([sys.executable,'-u','-B',str(R/'code/run_four.py')]+args,cwd=R,env=env,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
 try:
  while p.poll() is None:
   family=[psutil.Process(p.pid)]+psutil.Process(p.pid).children(recursive=True);rss=sum(q.memory_info().rss for q in family if q.is_running());peak=max(peak,rss)
   data=dict(pid=p.pid,supervisor_pid=os.getpid(),state='running',started_utc=datetime.datetime.fromtimestamp(start,datetime.timezone.utc).isoformat(),elapsed_s=time.time()-start,peak_RSS_bytes=peak,threads=int(threads),args=args)
   tmp=record.with_suffix('.tmp');tmp.write_text(json.dumps(data));os.replace(tmp,record)
   if time.time()-start>timeout or rss>64*2**30 or psutil.virtual_memory().available<32*2**30:
    reason='timeout or memory guard';os.killpg(p.pid,15);p.wait(timeout=30);break
   time.sleep(2)
 except BaseException:
  if p.poll() is None:os.killpg(p.pid,15)
  raise
 data.update(state='complete' if p.returncode==0 else 'failed',exit_code=p.returncode,reason=reason,elapsed_s=time.time()-start,peak_RSS_bytes=peak,finished_utc=datetime.datetime.now(datetime.timezone.utc).isoformat());record.write_text(json.dumps(data,indent=2))
sys.exit(p.returncode or 0)
