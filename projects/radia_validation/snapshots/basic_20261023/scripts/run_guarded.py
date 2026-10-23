import sys,os,pathlib,time,json,subprocess
import psutil
root=pathlib.Path(__file__).resolve().parents[1]
name=sys.argv[1];limit=float(sys.argv[2]) if len(sys.argv)>2 else 90
path=root/'scripts'/name
assert path.parent==root/'scripts' and path.is_file()
t=time.perf_counter();reason=None;peak=0
with (root/'logs'/(path.stem+'-guarded.log')).open('w',encoding='utf-8') as log:
    child=subprocess.Popen([sys.executable,'-B',str(path)],stdout=log,stderr=subprocess.STDOUT,cwd=root)
    proc=psutil.Process(child.pid)
    proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    while child.poll() is None:
        try:
            processes=[proc]+proc.children(recursive=True)
            resident=sum(p.memory_info().rss for p in processes if p.is_running())
            peak=max(peak,resident)
            if time.perf_counter()-t>limit: reason='wall time limit'
            if peak>1024**3: reason='1 GiB RAM limit'
            if reason:child.terminate();child.wait();break
        except psutil.NoSuchProcess:break
        time.sleep(.1)
result={'script':name,'exit_code':child.returncode,'elapsed_s':time.perf_counter()-t,'sampled_peak_process_tree_rss_bytes':peak,'limit_seconds':limit,'terminated_reason':reason}
(root/'results'/(path.stem+'-process.json')).write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))

