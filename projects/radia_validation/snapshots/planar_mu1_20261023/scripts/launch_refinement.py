"""Launch one bounded job with process-tree guard. Never run solvers concurrently."""
import datetime,json,os,pathlib,subprocess,sys,time
import psutil
ROOT=pathlib.Path(__file__).resolve().parents[1];ADD=ROOT/'refinement_20261023'
def main():
    mode=sys.argv[1]
    if mode not in ('preflight','fem','radia'):raise SystemExit('Unknown mode')
    case=json.loads((ADD/'inputs/case.json').read_text());release=json.loads((ADD/'inputs/release.json').read_text())
    if release.get('released') is not True:raise SystemExit('Not released')
    dest=ADD/'runs'/(datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+mode);dest.mkdir()
    env=os.environ.copy()
    for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','NGS_NUM_THREADS'):env[key]='1'
    env['MKL_THREADING_LAYER']='SEQUENTIAL';env['PYTHONDONTWRITEBYTECODE']='1'
    def snapshot():
        rows={};psutil.process_iter.cache_clear()
        for p in psutil.process_iter(['pid','name','create_time']):
            try:
                t=p.cpu_times();rows[p.pid]={'name':p.info['name'],'created':p.info['create_time'],'cpu_s':t.user+t.system}
            except (psutil.NoSuchProcess,psutil.AccessDenied):pass
        return rows
    before=snapshot();start=time.perf_counter();samples=[];peak=0;reason=None;owned=set();last=-1;psutil.cpu_percent(interval=None)
    with (dest/'run.log').open('w',encoding='utf-8') as log:
        child=subprocess.Popen([case['environment_python'],'-B',str(ROOT/'scripts/refinement_job.py'),mode,str(dest)],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        proc=psutil.Process(child.pid);proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        while child.poll() is None:
            try:
                tree=[proc]+proc.children(recursive=True);owned.update(p.pid for p in tree);rss=sum(p.memory_info().rss for p in tree if p.is_running());peak=max(peak,rss);elapsed=time.perf_counter()-start
                if elapsed-last>=.5:
                    try:phase=json.loads((dest/'phase.json').read_text())['phase']
                    except (OSError,ValueError):phase='import'
                    samples.append({'elapsed_s':elapsed,'system_cpu_percent_all_logical_CPUs':psutil.cpu_percent(interval=None),'available_RAM_bytes':psutil.virtual_memory().available,'run_tree_RSS_bytes':rss,'phase':phase});last=elapsed
                if rss>8*2**30:reason='8GiB process-tree RSS cap'
                if elapsed>case['execution']['wall_limit_s']:reason='600s wall cap'
                if reason:
                    for p in reversed(tree):
                        try:p.terminate()
                        except psutil.NoSuchProcess:pass
                    break
            except psutil.NoSuchProcess:break
            time.sleep(.1)
    code=child.wait();after=snapshot();other=[]
    for pid,r in after.items():
        old=before.get(pid)
        if old and old['created']==r['created'] and pid not in owned and pid not in (0,os.getpid()):
            delta=r['cpu_s']-old['cpu_s']
            if delta>.01:other.append({'pid':pid,'name':r['name'],'CPU_seconds_during_run':delta})
    other.sort(key=lambda r:r['CPU_seconds_during_run'],reverse=True)
    host={'logical_CPUs':psutil.cpu_count(),'samples':samples,'top_other_process_CPU_deltas':other[:20],'limitation':'Accessible processes alive at both endpoints only; not an isolation claim.'}
    (dest/'host_load.json').write_text(json.dumps(host,indent=2),encoding='utf-8')
    receipt={'mode':mode,'elapsed_process_wall_s':time.perf_counter()-start,'peak_sampled_process_tree_RSS_bytes':peak,'exit_code':code,'termination_reason':reason,'output':str(dest),'release':release}
    (dest/'process.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8');print(json.dumps(receipt,indent=2))
    if code:raise SystemExit(code)
if __name__=='__main__':main()
