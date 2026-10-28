"""Wait for this case's existing optimizer, then validate its terminal candidate once."""
from pathlib import Path
import json,time,subprocess,sys,os,datetime
R=Path(__file__).resolve().parent
def load(p):return json.loads(p.read_text(encoding='utf8'))
def event(stage,**kw):
 d=dict(stage=stage,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),**kw)
 t=R/'logs/validation_supervisor.pending';t.write_text(json.dumps(d,indent=2));os.replace(t,R/'logs/validation_supervisor.json');print(json.dumps(d),flush=True)
lock=R/'logs/validation_supervisor.lock'
with lock.open('x') as f:f.write(str(os.getpid()))
try:
 event('waiting_for_existing_optimizer');started=time.monotonic()
 while True:
  j=load(R/'logs/optimize_base_job.json')
  if j['status']!='running':break
  if time.monotonic()-started>7500:raise RuntimeError('Optimizer wait timeout')
  time.sleep(3)
 assert j['status']=='completed' and j['exit_code']==0,j
 o=load(R/'results/optimizer_result.json');s=load(R/'results/selected_candidate.json')
 assert s['record']['mean_B_T']>=.06 and s['record']['strength_constraints_passed']
 assert o['exception'] in [None,'PracticalPlateau'],o['stop_reason']
 assert all(not (R/'validation'/label/'results/validation.json').exists() for label in ['base','refined','expanded'])
 subprocess.run([sys.executable,'-B',str(R/'prepare_validations.py'),'--sync'],cwd=R,check=True)
 event('validating_three_independent_cases',threads_each=4)
 jobs=[]
 for label in ['base','refined','expanded']:
  d=R/'validation'/label
  p=subprocess.Popen([sys.executable,'-B',str(d/'phase_driver.py'),'validate','--label',label,'--threads','4','--timeout','1200'],cwd=d,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  jobs.append((label,p))
 results={label:p.wait() for label,p in jobs}
 assert all(v==0 for v in results.values()),results
 values={label:load(R/'validation'/label/'results/validation.json')['mean_B_T'] for label in results}
 event('raw_validation_complete',mean_B_T=values,all_mean_constraints_passed=all(v>=.06 for v in values.values()))
finally:
 lock.unlink()
