"""Sequential bounded worker. 8 NGSolve workers, BLAS1, BELOW_NORMAL."""
import os,sys,pathlib,json,subprocess,time,datetime,shutil
import psutil
ROOT=pathlib.Path(__file__).resolve().parents[1]
mode=sys.argv[1];h=float(sys.argv[2]) if len(sys.argv)>2 else 6.
dest=ROOT/'runs'/(datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+mode+'_'+str(h)+'mm');dest.mkdir()
shutil.copytree(ROOT/'code',dest/'code_snapshot',ignore=shutil.ignore_patterns('__pycache__'))
env=os.environ.copy()
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','NGS_NUM_THREADS']:env[k]='1'
env['MKL_THREADING_LAYER']='SEQUENTIAL';env['PYTHONDONTWRITEBYTECODE']='1'
env['RADIA_PM_MAXH_MM']=sys.argv[3] if len(sys.argv)>3 else '3'
env['RADIA_NONLINEAR']=sys.argv[4] if len(sys.argv)>4 else 'energy-newton'
def snapshot():
    rows={}
    for p in psutil.process_iter(['pid','name','create_time']):
        try:
            t=p.cpu_times();rows[p.pid]=[p.info['name'],p.info['create_time'],t.user+t.system]
        except (psutil.NoSuchProcess,psutil.AccessDenied):pass
    return rows
before=snapshot();start=time.perf_counter();samples=[];peakrss=peakcommit=0;reason=None;owned=set();psutil.cpu_percent(None)
with (dest/'run.log').open('w',encoding='utf-8') as log:
    child=subprocess.Popen([sys.executable,'-B',str(ROOT/'code/worker.py'),mode,str(h),str(dest)],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
    proc=psutil.Process(child.pid);proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    while child.poll() is None:
        try:
            tree=[proc]+proc.children(recursive=True);owned.update(p.pid for p in tree);mis=[p.memory_info() for p in tree]
            rss=sum(m.rss for m in mis);commit=sum(getattr(m,'private',m.vms) for m in mis);peakrss=max(peakrss,rss);peakcommit=max(peakcommit,commit)
            elapsed=time.perf_counter()-start;avail=psutil.virtual_memory().available
            try:phase=json.loads((dest/'phase.json').read_text())
            except (OSError,ValueError):phase={}
            samples.append({'s':elapsed,'RSS':rss,'private_commit':commit,'available_RAM':avail,'host_CPU_percent':psutil.cpu_percent(None),'phase':phase})
            (dest/'monitor_live.json').write_text(json.dumps(samples[-1]))
            if (dest/'STOP_REQUESTED').exists():reason='Owned worker stopped on diagnostic control request'
            if rss>16*2**30 or commit>24*2**30:reason='16GiB RSS / 24GiB private commit guard'
            if avail<12*2**30:reason='Available RAM below 12GiB guard'
            if elapsed>900:reason='900s wall guard'
            if reason:
                for p in reversed(tree):
                    try:p.terminate()
                    except psutil.NoSuchProcess:pass
                break
        except psutil.NoSuchProcess:break
        time.sleep(.25)
    code=child.wait()
wall=time.perf_counter()-start;after=snapshot();other=[]
for pid,row in after.items():
    old=before.get(pid)
    if old and old[1]==row[1] and pid not in owned and pid not in (0,os.getpid()):
        delta=row[2]-old[2]
        if delta>.01:other.append({'pid':pid,'name':row[0],'CPU_s':delta})
other.sort(key=lambda r:r['CPU_s'],reverse=True)
record={'mode':mode,'iron_maxh_mm':h,'wall_s':wall,'peak_sampled_tree_RSS_bytes':peakrss,'peak_sampled_tree_private_commit_bytes':peakcommit,'exit_code':code,'termination_reason':reason,'output':str(dest),'includes':'interpreter, imports, new mesh generation, all worker actions, saving and exit; excludes launcher snapshot/report overhead','threads':8,'BLAS_threads':1,'priority':'BELOW_NORMAL'}
(dest/'process.json').write_text(json.dumps(record,indent=2));(dest/'host_load.json').write_text(json.dumps({'samples':samples,'other_process_CPU_deltas':other[:20],'logical_CPUs':psutil.cpu_count()},indent=2));print(json.dumps(record,indent=2),flush=True)
sys.exit(code)
