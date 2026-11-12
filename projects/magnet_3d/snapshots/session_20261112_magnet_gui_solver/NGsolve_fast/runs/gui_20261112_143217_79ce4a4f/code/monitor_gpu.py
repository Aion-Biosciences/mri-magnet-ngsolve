"""Low-rate device telemetry. Device utilization includes other desktop activity."""
import csv,datetime,json,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
start=datetime.datetime.now(datetime.timezone.utc).isoformat()
with (ROOT/'logs/GPU_usage.csv').open('x',newline='',encoding='utf-8') as f:
    writer=csv.writer(f)
    writer.writerow(['utc','gpu_percent','memory_used_MiB','memory_total_MiB','power_W','error'])
    while not (ROOT/'telemetry.stop').exists():
        utc=datetime.datetime.now(datetime.timezone.utc).isoformat()
        try:
            p=subprocess.run(['nvidia-smi','--query-gpu=utilization.gpu,memory.used,memory.total,power.draw','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=4)
            if p.returncode:raise RuntimeError(p.stderr.strip())
            row=next(csv.reader(p.stdout.splitlines()))
            writer.writerow([utc,*[v.strip() for v in row],''])
        except Exception as e:writer.writerow([utc,'','','','',str(e)])
        f.flush()
        time.sleep(5)
(ROOT/'logs/GPU_usage_metadata.json').write_text(json.dumps(dict(start_utc=start,end_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),sampling_s=5,scope='whole device including desktop; starts before initial validation',does_not_certify_numerical_progress=True),indent=2)+'\n')
