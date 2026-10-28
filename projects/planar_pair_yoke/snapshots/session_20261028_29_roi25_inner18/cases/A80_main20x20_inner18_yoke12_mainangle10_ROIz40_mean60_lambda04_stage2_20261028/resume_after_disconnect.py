from pathlib import Path
import json,datetime,hashlib,ast
R=Path(__file__).resolve().parent;now=datetime.datetime.now(datetime.timezone.utc).isoformat()
def read(p):return json.loads(p.read_text(encoding='utf8'))
def write(p,x):p.write_text(json.dumps(x,indent=2),encoding='utf8')
old=R/'.progress/scaled_mainangle_retry-20261028T134503-d1470cb9/status.json';r=read(old)
write(R/'validation/disconnected_monitor_original.json',r)
r.update(status='interrupted',reason='Executor transport lost; after reconnect no matching driver/workers remained. Reconciled from process enumeration.',reconciled_utc=now)
r['heartbeat'].update(child_alive=False,reconciled_utc=now);write(old,r)
b=read(R/'active_batch.json');write(R/'batches/scaled_0014/interruption.json',{'observed_utc':now,'prior_active_batch':b,'matching_processes_after_reconnect':[],'candidate_completed':False})
b.update(status='interrupted',reconciled_utc=now);write(R/'active_batch.json',b)
p=R/'code/run_scaled.py';s=p.read_text(encoding='utf8')
write(R/'validation/disconnection_resume.json',{'utc':now,'seed':'results/best_feasible.json','seed_measured_utc':read(R/'results/best_feasible.json')['record'].get('utc'),'seed_sha256':hashlib.sha256((R/'results/best_feasible.json').read_bytes()).hexdigest(),'SLSQP_Hessian_history_reset':True,'prior_accepted_history_preserved':True,'physical_or_accuracy_changes':False,'previous_driver_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'matching_processes_after_reconnect':[]})
oldline="ini=json.loads((ROOT/'results/initial_candidate.json').read_text());x=np.array(ini['x_rad']);scale=1/ini['J'];best=ini if ini['record']['mean_feasible'] else None;calls=max([int(p.name.split('_')[-1]) for p in (ROOT/'batches').glob('scaled_*')]+[0]);iteration=0;history=[];cache={x.tobytes():ini};started=time.monotonic();completed=[]"
newline="ini=json.loads((ROOT/'results/initial_candidate.json').read_text());seed=json.loads((ROOT/'results/best_feasible.json').read_text());x=np.array(seed['x_rad']);scale=1/ini['J'];best=seed;calls=max([int(p.name.split('_')[-1]) for p in (ROOT/'batches').glob('scaled_*')]+[0]);history=json.loads((ROOT/'results/history.json').read_text());iteration=max([r['iteration'] for r in history]+[0]);cache={x.tobytes():seed,np.array(ini['x_rad']).tobytes():ini};started=time.monotonic();completed=[]"
assert oldline in s;s=s.replace(oldline,newline);ast.parse(s)
(R/'code/run_resume.py').write_text(s,encoding='utf8')
write(R/'results/history_before_disconnect_resume.json',read(R/'results/history.json'))
print(json.dumps({'status':'resume_prepared','iteration_offset':read(R/'results/history.json')[-1]['iteration'],'seed_mean_mT':read(R/'results/best_feasible.json')['record']['mean_B_T']*1000}))
