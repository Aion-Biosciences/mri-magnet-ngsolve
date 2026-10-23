"""Explicit one-shot launcher, never a scheduler. Do not release before CPU benchmark ends."""
import os,sys,json,pathlib,datetime,subprocess,time
ROOT=pathlib.Path(__file__).resolve().parents[1]
def main():
    script=sys.argv[1] if len(sys.argv)>1 else 'run_comparison.py'
    if script not in ('run_comparison.py','diagnostics.py','audit_saved_material.py'):raise SystemExit('Unrecognized local run script')
    release=json.loads((ROOT/'inputs/execution_release.json').read_text(encoding='utf-8'))
    if release.get('released') is not True:raise SystemExit('PREPARED_NOT_RUN: parent CPU-completion confirmation is pending; no solver or mesh started.')
    import psutil
    case=json.loads((ROOT/'inputs/case.json').read_text(encoding='utf-8'));policy=case['execution'];stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    dest=ROOT/'runs'/stamp;dest.mkdir(parents=True,exist_ok=False)
    env=os.environ.copy()
    for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','NGS_NUM_THREADS'):env[key]='1'
    env['MKL_THREADING_LAYER']='SEQUENTIAL';env['PYTHONDONTWRITEBYTECODE']='1'
    def snapshot():
        psutil.process_iter.cache_clear()
        rows={}
        for p in psutil.process_iter(['pid','name','create_time','cpu_times']):
            try:
                v=p.info;c=p.cpu_times()
                if c is not None:rows[str(v['pid'])]={'name':v['name'],'create_time':v['create_time'],'cpu_s':c.user+c.system}
            except (psutil.NoSuchProcess,psutil.AccessDenied):pass
        return rows
    before=snapshot();samples=[];psutil.cpu_percent(interval=None)
    reason=None;peak=0;start=time.perf_counter();last_sample=-1.;owned=set()
    with (dest/'run.log').open('w',encoding='utf-8') as log:
        child=subprocess.Popen([case['environment_python'],'-B',str(ROOT/'scripts'/script),str(dest)],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        proc=psutil.Process(child.pid);proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        while child.poll() is None:
            try:
                tree=[proc]+proc.children(recursive=True);rss=sum(p.memory_info().rss for p in tree if p.is_running());peak=max(peak,rss);owned.update(p.pid for p in tree)
                elapsed=time.perf_counter()-start
                if elapsed-last_sample>=.5:
                    phase={}
                    try:phase=json.loads((dest/'phase.json').read_text(encoding='utf-8'))
                    except (OSError,ValueError):pass
                    samples.append({'elapsed_s':elapsed,'system_cpu_percent_all_logical_CPUs':psutil.cpu_percent(interval=None),'available_RAM_bytes':psutil.virtual_memory().available,'run_tree_RSS_bytes':rss,'phase':phase.get('phase','import')})
                    last_sample=elapsed
                if peak>policy['process_tree_RSS_limit_MiB']*2**20:reason='RSS cap'
                if time.perf_counter()-start>policy['wall_limit_s']:reason='wall time cap'
                if reason:
                    # Terminate only this run's descendants; Windows venv launcher has a child interpreter.
                    descendants=proc.children(recursive=True)
                    for p in reversed(descendants):
                        try:p.terminate()
                        except psutil.NoSuchProcess:pass
                    try:proc.terminate()
                    except psutil.NoSuchProcess:pass
                    child.wait(timeout=10);break
            except psutil.NoSuchProcess:break
            time.sleep(.1)
    after=snapshot();other=[]
    for pid,row in after.items():
        old=before.get(pid)
        if old and old['create_time']==row['create_time'] and int(pid) not in owned and int(pid) not in (0,os.getpid()):
            delta=row['cpu_s']-old['cpu_s']
            if delta>.01:other.append({'pid':int(pid),'name':row['name'],'CPU_seconds_during_run':delta})
    other.sort(key=lambda v:v['CPU_seconds_during_run'],reverse=True)
    (dest/'host_load.json').write_text(json.dumps({'logical_CPUs':psutil.cpu_count(),'samples':samples,'top_other_process_CPU_deltas':other[:20],'limitation':'Deltas only include processes alive at both endpoints; not a benchmark isolation claim.'},indent=2),encoding='utf-8')
    receipt={'elapsed_process_wall_s':time.perf_counter()-start,'peak_sampled_process_tree_RSS_bytes':peak,'exit_code':child.wait(),
        'termination_reason':reason,'output':str(dest),'release':release,'script':script}
    (dest/'process.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8');print(json.dumps(receipt,indent=2))
if __name__=='__main__':main()
