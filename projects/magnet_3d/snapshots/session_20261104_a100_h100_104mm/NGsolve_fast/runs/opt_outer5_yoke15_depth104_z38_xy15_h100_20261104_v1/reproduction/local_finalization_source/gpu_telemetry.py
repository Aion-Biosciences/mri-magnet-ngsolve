"""One persistent nvidia-smi sampler; one-second device samples, no solver changes."""
import csv,json,subprocess,threading,time
from datetime import datetime,timezone
from pathlib import Path
FIELDS=['gpu_timestamp','index','uuid','util_gpu_percent','util_memory_percent','memory_used_MiB','memory_total_MiB','power_W','temperature_C','clock_sm_MHz','pstate']
def utc():return datetime.now(timezone.utc).isoformat()
def read(p):
 try:return json.loads(p.read_text())
 except (OSError,json.JSONDecodeError):return {}
def parse(line):
 values=next(csv.reader([line]));assert len(values)==len(FIELDS),(len(values),line)
 row=dict(zip(FIELDS,[v.strip() for v in values]))
 for key in FIELDS[3:-1]:row[key]=float(row[key])
 row['index']=int(row['index']);assert row['index']==0
 assert 0<=row['util_gpu_percent']<=100 and row['memory_used_MiB']>=0
 return row
class Recorder:
 def __init__(self,root):
  self.root=Path(root);self.rows=[];self.errors=[];self.started=time.monotonic();self.started_utc=utc();self.ready=threading.Event()
  self.command=['nvidia-smi','--query-gpu=timestamp,index,uuid,utilization.gpu,utilization.memory,memory.used,memory.total,power.draw,temperature.gpu,clocks.sm,pstate','--format=csv,noheader,nounits','--loop-ms=1000']
  self.stderr=(self.root/'logs/gpu_full_period.stderr.log').open('x')
  self.process=subprocess.Popen(self.command,stdout=subprocess.PIPE,stderr=self.stderr,text=True,bufsize=1)
  self.thread=threading.Thread(target=self.consume,daemon=True);self.thread.start()
  if not self.ready.wait(12):self.close();raise RuntimeError('GPU sampler not ready; no computation released')
  assert not self.errors,'GPU telemetry failed before computation'
 def consume(self):
  with (self.root/'logs/gpu_full_period.jsonl').open('x') as f:
   for line in self.process.stdout:
    now=time.monotonic()
    try:
     row=parse(line);row.update(sequence=len(self.rows),utc=utc(),monotonic_s=now,elapsed_s=now-self.started)
     row['pipeline']=read(self.root/'logs/pipeline_stage.json')
     h=read(self.root/'heartbeat.json');row['optimizer_stage']=h.get('stage');row['last_numerical_event_utc']=h.get('last_numerical_event_utc')
     row['workers']=[{'mode':v.get('status',{}).get('mode') if isinstance(v.get('status'),dict) else None,'label':v.get('label'),'retained_idle':v.get('retained_idle'), 'status':v.get('status')} for v in h.get('workers',[])]
     self.rows.append(row);f.write(json.dumps(row,allow_nan=False)+'\n');f.flush();self.ready.set()
    except BaseException as e:
     self.errors.append({'utc':utc(),'error':repr(e),'raw':line[:300]});self.ready.set()
 def check(self):assert self.thread.is_alive() and self.process.poll() is None and not self.errors,'GPU sampler stopped or malformed'
 def close(self):
  if self.process.poll() is None:self.process.terminate()
  self.thread.join(timeout=5);self.process.wait(timeout=5);self.stderr.close();self.finished=time.monotonic()
  intervals=[b['monotonic_s']-a['monotonic_s'] for a,b in zip(self.rows,self.rows[1:])]
  gaps=[{'after_sequence':i,'seconds':v} for i,v in enumerate(intervals) if v>2.5]
  coverage=dict(started_utc=self.started_utc,finished_utc=utc(),rows=len(self.rows),requested_interval_s=1.,errors=self.errors,gaps_over_2_5s=gaps,
   max_interval_s=max(intervals,default=None),first_sample_delay_s=self.rows[0]['elapsed_s'] if self.rows else None,
   last_sample_to_recorder_end_s=self.finished-self.rows[-1]['monotonic_s'] if self.rows else None,
   sequence_contiguous=all(r['sequence']==i for i,r in enumerate(self.rows)),passed=bool(self.rows) and not self.errors and not gaps,
   note='Discrete 1s device utilization samples, not continuous kernel occupancy. Pipeline and last heartbeat status are attached; heartbeat does not prove numerical progress.')
  (self.root/'logs/gpu_coverage.json').write_text(json.dumps(coverage,indent=2)+'\n')
  return coverage
if __name__=='__main__':
 sample='2026/11/04 10:00:00.000, 0, GPU-example, 30, 5, 1000, 81559, 180.5, 45, 1590, P0'
 assert parse(sample)['util_gpu_percent']==30
 try:parse('bad')
 except AssertionError:pass
 else:raise AssertionError('Malformed telemetry accepted')
 print(json.dumps({'parser_regression':True,'GPU_queries':0}))
