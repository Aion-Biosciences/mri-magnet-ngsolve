from pathlib import Path
import psutil,json,time,datetime,hashlib,os
R=Path(__file__).resolve().parent;cut=datetime.datetime.now(datetime.timezone.utc);out=R/'migration';out.mkdir(exist_ok=True)
deadline=time.monotonic()+600
while True:
 p=R/'results/optimization_result.json'
 try:r=json.loads(p.read_text())
 except (FileNotFoundError,PermissionError,json.JSONDecodeError):r={}
 if r.get('termination',{}).get('reason')=='STOP_REQUESTED' and datetime.datetime.fromisoformat(r['utc'])>cut:break
 if time.monotonic()>deadline:raise RuntimeError('Safe-boundary pause timeout; no process was killed')
 time.sleep(.5)
best=R/'results/best_feasible.json';b=best.read_bytes();q=json.loads(b);assert q['record']['mean_feasible']
(out/'local_best_checkpoint.json').write_bytes(b)
(out/'history_local.json').write_bytes((R/'results/history.json').read_bytes())
targets=[]
for p in psutil.process_iter(['pid','name','cmdline']):
 try:
  cmd=' '.join(p.info['cmdline'] or [])
  if 'python' in (p.info['name'] or '').lower() and 'run_resume.py' in cmd and p.cwd().lower()==str(R).lower():targets.append(p)
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
terminated=[]
for p in targets:
 for child in p.children(recursive=True):
  try:child.terminate();terminated.append(child.pid)
  except psutil.NoSuchProcess:pass
 try:p.terminate();terminated.append(p.pid)
 except psutil.NoSuchProcess:pass
psutil.wait_procs(targets,timeout=10)
record={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'reason':'USER_REQUESTED_EC2_MIGRATION','checkpoint_sha256':hashlib.sha256(b).hexdigest(),'measured_utc':q['record'].get('utc'),'mean_mT':q['record']['mean_B_T']*1000,'weighted_RMS_ppm':q['record']['weighted_RMS_ppm'],'outer_deg':q['outer_angle_deg'],'terminated_task_tree_pids':terminated,'local_optimizer_iterations':r['iterations'],'numerical_conditions_changed':False}
(out/'local_pause.json').write_text(json.dumps(record,indent=2));print(json.dumps(record))
