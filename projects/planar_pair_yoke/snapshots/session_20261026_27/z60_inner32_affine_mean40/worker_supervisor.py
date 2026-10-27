"""Own one isolated numerical job, retain results, and enforce time/RSS/resource limits."""
import argparse,datetime,json,os,signal,subprocess,time,shutil
from pathlib import Path
import psutil
B=Path(__file__).resolve().parent;D=json.loads((B/'deployment.json').read_text());OLD=Path(D['existing_environment'])
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def dump(p,d):
 q=p.with_suffix('.pending');q.write_text(json.dumps(d,indent=2)+'\n');os.replace(q,p)
def main():
 p=argparse.ArgumentParser();p.add_argument('--name',required=True);p.add_argument('--mode',choices=['mesh','check-start','optimize','validate'],required=True);p.add_argument('--threads',type=int,required=True);p.add_argument('--case');p.add_argument('--timeout',type=float,default=1800);p.add_argument('--max-gib',type=float,default=32);p.add_argument('--cpus');p.add_argument('--prepared',action='store_true');p.add_argument('--allow-independent-validation',action='store_true');a=p.parse_args()
 assert 1<=a.threads<=24 and '/' not in a.name and '..' not in a.name
 own={os.getpid()}|{p.pid for p in psutil.Process().parents()};others=[]
 for proc in psutil.process_iter():
  try:
   cmd=proc.cmdline()
   if proc.pid not in own and proc.status()!=psutil.STATUS_ZOMBIE and cmd and cmd[0]==str(OLD/'env/bin/python') and any(x.endswith('/run_ec2.py') for x in cmd):others.append((proc,cmd))
  except (psutil.NoSuchProcess,psutil.AccessDenied):pass
 if others:
  assert a.mode in ['mesh','validate'] and a.allow_independent_validation and a.prepared,('Numerical worker already running',[p.pid for p,c in others])
  import hashlib
  target='results/selected_candidate.json' if a.mode=='validate' else 'config/case.json'
  expected=hashlib.sha256((B/'runs'/a.name/target).read_bytes()).hexdigest()
  mycpus=set(map(int,(a.cpus or ','.join(map(str,range(a.threads)))).split(',')))
  assert len(others)<3
  for proc,cmd in others:
   assert '--mode' in cmd and cmd[cmd.index('--mode')+1]==a.mode
   scripts=[Path(x) for x in cmd if x.endswith('/run_ec2.py')];assert len(scripts)==1
   jobroot=scripts[0].parent;assert jobroot.parent==B/'runs' and jobroot.name.startswith('validation_' if a.mode=='validate' else 'mesh_')
   assert hashlib.sha256((jobroot/target).read_bytes()).hexdigest()==expected
   assert mycpus.isdisjoint(proc.cpu_affinity())
 assert psutil.virtual_memory().available>64*2**30 and shutil.disk_usage(B).free>2*2**30
 job=B/'runs'/a.name
 if a.prepared:assert job.is_dir() and not (job/'RUNNING.lock').exists()
 else:shutil.copytree(B/'template',job)
 for n in ['logs','results','checkpoints','plots','tmp']:(job/n).mkdir(exist_ok=True)
 env=dict(os.environ);env.update({'PATH':str(OLD/'env/bin')+':/usr/bin:/bin','PYTHONPATH':str(OLD/'install/lib/python3.11/site-packages'),'LD_LIBRARY_PATH':str(OLD/'install/lib')+':'+str(OLD/'env/lib'),'TMPDIR':str(job/'tmp'),'XDG_CACHE_HOME':str(B/'cache'),'PYTHONDONTWRITEBYTECODE':'1','OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','NUMEXPR_NUM_THREADS':'1'})
 cpus=a.cpus or ','.join(map(str,range(a.threads)));assert len(cpus.split(','))==a.threads
 cmd=['taskset','-c',cpus,'nice','-n','5','/usr/bin/time','-v','-o',str(job/'logs/resource_time.txt'),str(OLD/'env/bin/python'),'-B',str(job/'run_ec2.py'),'--mode',a.mode,'--threads',str(a.threads)]
 if a.case:cmd+=['--case',a.case]
 state=B/'job_states'/(a.name+'.json');start=time.monotonic();peak=0;child=None
 try:
  with (job/'logs/console.log').open('xb') as f:
   child=subprocess.Popen(cmd,cwd=job,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
   while child.poll() is None:
    try:procs=[psutil.Process(child.pid)]+psutil.Process(child.pid).children(recursive=True);rss=sum(x.memory_info().rss for x in procs if x.is_running())
    except psutil.NoSuchProcess:rss=0
    peak=max(peak,rss);elapsed=time.monotonic()-start
    dump(state,{'UTC':utc(),'stage':'running','mode':a.mode,'name':a.name,'threads':a.threads,'CPUs':cpus,'supervisor_PID':os.getpid(),'worker_PID':child.pid,'elapsed_s':elapsed,'peak_RSS_GiB':peak/2**30,'current_RSS_GiB':rss/2**30,'available_GiB':psutil.virtual_memory().available/2**30})
    if elapsed>a.timeout or peak>a.max_gib*2**30 or psutil.virtual_memory().available<64*2**30 or shutil.disk_usage(B).free<2*2**30:raise RuntimeError('Time/memory/disk watchdog')
    time.sleep(2)
  result={'UTC':utc(),'stage':'complete' if child.returncode==0 else 'failed','returncode':child.returncode,'name':a.name,'mode':a.mode,'threads':a.threads,'CPUs':cpus,'external_s':time.monotonic()-start,'peak_RSS_GiB':peak/2**30}
  dump(state,result);print(json.dumps(result),flush=True)
  if child.returncode:raise RuntimeError('Numerical worker exit code '+str(child.returncode))
 except BaseException as exc:
  if child and child.poll() is None:
   os.killpg(child.pid,signal.SIGTERM)
   try:child.wait(timeout=15)
   except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait(timeout=10)
  dump(state,{'UTC':utc(),'stage':'failed','error':repr(exc),'name':a.name,'external_s':time.monotonic()-start,'peak_RSS_GiB':peak/2**30});raise
if __name__=='__main__':main()
