import os,time,subprocess,json,sys,datetime
from pathlib import Path
import psutil
R=Path(__file__).resolve().parent;name=sys.argv[1];timeout=float(sys.argv[2]);args=sys.argv[3:]
sys.path.insert(0,str(R/'code'))
from resource_slots import worker_slot
resource_scope=Path(os.environ.get('NGS_RESOURCE_ROOT',str(R)))
resource_lease=worker_slot(resource_scope,5)
resource_lease.__enter__()
for d in ['tmp','cache','logs']:(R/d).mkdir(exist_ok=True)
env=dict(os.environ);env.update(TMPDIR=str(R/'tmp'),TMP=str(R/'tmp'),TEMP=str(R/'tmp'),XDG_CACHE_HOME=str(R/'cache'),MPLCONFIGDIR=str(R/'cache'),PYTHONDONTWRITEBYTECODE='1')
for k in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS']:env[k]='1'
log=R/'logs'/f'{name}.log';record=R/'logs'/f'job_{name}.json';start=time.time();peak=0;reason=None
with log.open('x') as f:
 p=subprocess.Popen([sys.executable,'-u','-B',str(R/'code/forward3d.py')]+args,cwd=R,env=env,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
 try:
  while p.poll() is None:
   proc=psutil.Process(p.pid);rss=sum(q.memory_info().rss for q in [proc]+proc.children(recursive=True) if q.is_running());peak=max(peak,rss)
   data=dict(pid=p.pid,supervisor_pid=os.getpid(),state='running',started_utc=datetime.datetime.fromtimestamp(start,datetime.timezone.utc).isoformat(),elapsed_s=time.time()-start,peak_RSS_bytes=peak,args=args)
   tmp=record.with_suffix('.tmp');tmp.write_text(json.dumps(data));os.replace(tmp,record)
   if time.time()-start>timeout or rss>64*2**30 or psutil.virtual_memory().available<32*2**30:
    reason='timeout or memory guard';os.killpg(p.pid,15);p.wait(timeout=30);break
   time.sleep(3)
 except BaseException:
  if p.poll() is None:os.killpg(p.pid,15)
  raise
 data.update(state='complete' if p.returncode==0 else 'failed',exit_code=p.returncode,reason=reason,elapsed_s=time.time()-start,peak_RSS_bytes=peak,finished_utc=datetime.datetime.now(datetime.timezone.utc).isoformat());record.write_text(json.dumps(data,indent=2))
resource_lease.__exit__(None,None,None)
sys.exit(p.returncode or 0)
