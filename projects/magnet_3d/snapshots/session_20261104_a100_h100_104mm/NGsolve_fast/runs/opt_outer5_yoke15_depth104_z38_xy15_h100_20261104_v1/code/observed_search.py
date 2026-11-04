"""SLSQP logging only; delegates all numerical decisions to the preserved search."""
import csv,json,statistics,subprocess,threading,time
from pathlib import Path
from gpu_search import GPUSearch,selected_setup
from run_optimize_cpu import R,save,utc

FIELDS=['utc','iteration','overall_iteration','evaluation_count','gradient_count','elapsed_s','iteration_wall_s','J','raw_RMS_ppm','detrended_RMS_ppm','mean_mT','gx_T_m','gy_T_m','gz_T_m','gradient_norm_T_m','minimum_gap_mm','mean_margin_mT','feasible','best_J','best_raw_RMS_ppm','source_folder','boundary_field_evaluations','boundary_field_launch_s','field_launch_s','gradient_launch_s','sampled_gpu_peak_MiB','sampled_gpu_util_max_percent']
def gpu_sample():
 try:
  p=subprocess.run(['nvidia-smi','--query-gpu=memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=2)
  if p.returncode:return {'error':p.stderr.strip()}
  memory,util=[float(s.strip()) for s in p.stdout.splitlines()[0].split(',')]
  return {'utc':utc(),'used_MiB':memory,'util_percent':util}
 except (OSError,subprocess.TimeoutExpired) as e:return {'error':type(e).__name__}

class IterationRecorder:
 def __init__(self,root,clock=time.monotonic,prior_iterations=0,iteration_budget=30,phase=1):
  self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);self.clock=clock;self.start=self.last=clock();self.rows=[]
  self.prior_iterations=int(prior_iterations);self.iteration_budget=int(iteration_budget);self.phase=int(phase)
 def append(self,row):
  now=self.clock();row=dict(row,overall_iteration=self.prior_iterations+row['iteration'],utc=utc(),elapsed_s=now-self.start,iteration_wall_s=now-self.last);self.last=now;self.rows.append(row)
  with (self.root/'iterations.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(row,allow_nan=False)+'\n');f.flush()
  path=self.root/'iterations.csv';header=not path.exists()
  with path.open('a',newline='',encoding='utf8') as f:
   w=csv.DictWriter(f,fieldnames=FIELDS,extrasaction='ignore')
   if header:w.writeheader()
   w.writerow(row);f.flush()
  line=(f"ITER phase{self.phase}={row['iteration']:02d} overall={row['overall_iteration']:02d} | eval {row['evaluation_count']} | {row['iteration_wall_s']:.1f}s / elapsed {row['elapsed_s']:.1f}s | "
        f"J={row['J']:.7g} raw={row['raw_RMS_ppm']:.1f}ppm detrended={row['detrended_RMS_ppm']:.1f}ppm | "
        f"B={row['mean_mT']:.4f}mT g={row['gradient_norm_T_m']:.5f}T/m gap={row['minimum_gap_mm']:.6f}mm | "
        f"feasible={row['feasible']} bestJ={row['best_J']:.7g} boundaryFD_fields={row['boundary_field_evaluations']}")
  with (self.root/'iterations.txt').open('a',encoding='utf8') as f:f.write(line+'\n');f.flush()
  print(line,flush=True)
  if len(self.rows)>=3:
   window=self.rows[1:][-5:];times=[r['iteration_wall_s'] for r in window];remaining=max(0,self.iteration_budget-row['iteration'])
   terminal=[r.get('boundary_field_launch_s',0.)+r.get('gradient_launch_s',0.) for r in window]
   estimate=dict(utc=utc(),sample_iterations=[r['iteration'] for r in window],median_iteration_s=statistics.median(times),range_s=[min(times),max(times)],remaining_iteration_budget=remaining,
    optimization_remaining_median_s=remaining*statistics.median(times),optimization_remaining_range_s=[remaining*min(times),remaining*max(times)],
    terminal_gradient_allowance_s=statistics.median(terminal),
    optimization_remaining_including_terminal_gradient_s=remaining*statistics.median(times)+statistics.median(terminal),
    independent_validation_s=None,note='First callback excluded from steady estimate. Major callback costs include line searches and sensitivity fields. SLSQP can evaluate another gradient after its final callback, included separately as a measured allowance. Setup/compile/initial field precede this clock. Validation ETA awaits actual cold/p5 costs; not a completion guarantee.')
   save(self.root/'estimate.json',estimate)
  return row

class ObservedSearch(GPUSearch):
 def __init__(self):
  self.launch_events=[];self.gpu_samples=[];self.telemetry_stop=threading.Event();self.last_launch_count=0;self.last_sample_count=0
  super().__init__();self.recorder=IterationRecorder(R/'logs',prior_iterations=self.spec.get('prior_major_iterations',0),iteration_budget=self.spec['max_accepted_iterations'],phase=self.spec.get('continuation_phase',1));self.telemetry=threading.Thread(target=self.sample_loop,daemon=True);self.telemetry.start()
 def sample_loop(self):
  while not self.telemetry_stop.is_set():
   row=gpu_sample();self.gpu_samples.append(row)
   with (R/'logs/gpu_samples.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
   self.telemetry_stop.wait(10)
 def launch(self,folder,mode):
  start=time.monotonic();event=dict(utc=utc(),folder=str(folder),mode=mode,iteration=self.iteration)
  with (R/'logs/worker_events.jsonl').open('a') as f:f.write(json.dumps(dict(event,event='begin'))+chr(10));f.flush()
  try:
   result=super().launch(folder,mode);event['successful']=True;return result
  except BaseException:
   event['successful']=False;raise
  finally:
   event['wall_s']=time.monotonic()-start;event['finished_utc']=utc();self.launch_events.append(event)
   with (R/'logs/worker_events.jsonl').open('a') as f:f.write(json.dumps(dict(event,event='end'))+chr(10));f.flush()
   with (R/'logs/worker_stages.jsonl').open('a') as f:f.write(json.dumps(event)+'\n');f.flush()
 def callback(self,x):
  previous=len(self.history)
  try:return super().callback(x)
  finally:
   if len(self.history)>previous:
    c=self.cache[self.key(x)];events=self.launch_events[self.last_launch_count:];samples=self.gpu_samples[self.last_sample_count:];self.last_launch_count=len(self.launch_events);self.last_sample_count=len(self.gpu_samples)
    row=dict(iteration=self.iteration,evaluation_count=self.counter,gradient_count=self.calls,J=c['J'],raw_RMS_ppm=c['total_RMS_ppm'],detrended_RMS_ppm=c['residual_RMS_ppm'],mean_mT=c['mean_mT'],
      **{k:c[k] for k in ('gx_T_m','gy_T_m','gz_T_m','gradient_norm_T_m','minimum_gap_mm')},mean_margin_mT=c['mean_mT']-self.floor*1000,feasible=self.feasible(c),best_J=self.best['J'],best_raw_RMS_ppm=self.best['total_RMS_ppm'],source_folder=c['source_folder'],
      boundary_field_evaluations=sum(e['mode']=='field' and 'boundary_fd' in e['folder'] for e in events),boundary_field_launch_s=sum(e['wall_s'] for e in events if e['mode']=='field' and 'boundary_fd' in e['folder']),field_launch_s=sum(e['wall_s'] for e in events if e['mode']=='field'),gradient_launch_s=sum(e['wall_s'] for e in events if e['mode']!='field'),
      sampled_gpu_peak_MiB=max([s['used_MiB'] for s in samples if 'used_MiB' in s],default=None),sampled_gpu_util_max_percent=max([s['util_percent'] for s in samples if 'util_percent' in s],default=None),field_stage_times=c.get('timing_s'),mesh_stage_times=c.get('mesh_timing_s'),
      telemetry_note='GPU memory/utilization sampled each10s; peaks are samples, not continuous maxima. Major callback iterations are distinct from evaluation_count.')
    self.recorder.append(row)
 def close(self):
  self.telemetry_stop.set()
  if hasattr(self,'telemetry'):self.telemetry.join(timeout=3)
  super().close()

def main():
 spec=json.loads((R/'config/experiment.json').read_text());selected_setup(spec)
 assert spec['optimization_authorized']
 for name in ('gpu_preflight.json','initial_gradient_validation.json'):
  assert json.loads((R/'validation'/name).read_text())['passed'],name
 search=ObservedSearch()
 try:search.optimize()
 except BaseException as e:
  import traceback
  save(R/'results/failure.json',dict(utc=utc(),error=repr(e),traceback=traceback.format_exc()));search.emit('failed',error=repr(e));raise
 finally:search.close()

if __name__=='__main__':main()
