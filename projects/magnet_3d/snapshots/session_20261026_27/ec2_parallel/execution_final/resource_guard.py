"""Read-only host checks for staged process-count increases."""
import json,time,re
from pathlib import Path
import psutil
BASE=Path(__file__).resolve().parent
def load(p):return json.loads(Path(p).read_text())
def resource_check(processes,threads):
    rows=[r for r in load(BASE/'results/sweep_completed.json') if r['external']['threads']==threads]
    peaks=[r['external']['peak_process_tree_RSS_bytes'] for r in rows]
    time_files=[BASE/'logs'/(r['result']['tag']+'_time.txt') for r in rows]
    for path in (BASE/'results/fd').glob('*/completed_jobs.json'):
        result=path.parent/'result.json'
        if result.exists() and load(result)['threads']==threads:
            peaks.extend(r['peak_tree_RSS_bytes'] for r in load(path).values())
            time_files.extend(path.parent.glob('*_time.txt'))
    for path in time_files:
        if path.exists():
            match=re.search(r'Maximum resident set size \(kbytes\): (\d+)',path.read_text())
            if match:peaks.append(int(match[1])*1024)
    peak=max(peaks);available=psutil.virtual_memory().available;budget=1.35*peak;reserve=64*2**30
    sampled=[]
    for p in psutil.process_iter():
        try:p.cpu_percent();sampled.append(p)
        except (psutil.NoSuchProcess,psutil.AccessDenied):pass
    time.sleep(1);other=[]
    for p in sampled:
        try:
            cpu=p.cpu_percent();rss=p.memory_info().rss;cmd=' '.join(p.cmdline())
            if (cpu>50 or rss>2*2**30) and str(BASE) not in cmd:
                other.append({'PID':p.pid,'name':p.name(),'user':p.username(),'CPU_percent':cpu,'RSS_GiB':rss/2**30})
        except (psutil.NoSuchProcess,psutil.AccessDenied):pass
    cap_memory=max(0,int((available-reserve)//budget));cap_cpu=48//threads
    return {'processes':processes,'threads':threads,'host_available_GiB':available/2**30,
        'worst_measured_worker_peak_GiB':peak/2**30,'per_worker_margin_factor':1.35,
        'guarded_worker_GiB':budget/2**30,'host_reserve_GiB':64,
        'required_available_GiB':(reserve+processes*budget)/2**30,
        'memory_count_limit':cap_memory,'physical_CPU_count_limit':cap_cpu,
        'conservative_count_limit':min(cap_memory,cap_cpu,32),'unrelated_heavy_processes':other,
        'passed':available>=reserve+processes*budget and processes*threads<=48 and not other,
        'interpretation':'Conservative admission guard from observed workers; not a proof of an absolute hardware capacity.'}
