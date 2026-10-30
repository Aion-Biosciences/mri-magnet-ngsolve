"""Constrained 3D angle optimization. Only independently converged fields enter metrics."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import json,sys,time,math,hashlib,shutil,subprocess,threading,datetime,traceback
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import psutil
from scipy.optimize import minimize
from design3d import build,valid,stencil,constraints,constraint_jac,LO,HI
R=Path(__file__).resolve().parents[1]
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def save(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(f'.{os.getpid()}.{threading.get_ident()}.tmp');t.write_text(json.dumps(v,indent=2,allow_nan=False));os.replace(t,p)
class PracticalStop(Exception):pass
def scaled_objective(value,jacobian,start,unit):
 def point(z):return np.asarray(start)+unit*np.asarray(z)
 return (lambda z:value(point(z))),(lambda z:jacobian(point(z))*unit)
class Search:
 def __init__(self):
  self.spec=json.loads((R/'config/experiment.json').read_text(encoding='utf8'));self.template=json.loads((R/'config/geometry_template.json').read_text(encoding='utf8'));self.x0=np.array(self.spec['initial_x_rad']);self.floor=self.spec['mean_floor_T'];self.scale=1/self.spec['initial_J'];self.lock=threading.RLock();self.pool=ThreadPoolExecutor(max_workers=int(self.spec['maximum_concurrent_workers']));self.slots=threading.BoundedSemaphore(int(self.spec['maximum_concurrent_workers']));self.cache={};self.derivatives={};self.counter=0;self.calls=0;self.iteration=0;self.history=[];self.started=time.monotonic();self.active={};self.stop=threading.Event();self.stage='setup';self.last_numerical=None
  self.initial=json.loads((R/'baseline/fit_result.json').read_text(encoding='utf8'));cfg=build(self.template,self.x0,self.floor)
  self.initial.update(source_folder=str(R/'baseline'),mean_floor_T=self.floor,mean_margin_mT=self.initial['mean_mT']-self.floor*1000,mean_feasible=True,minimum_gap_mm=cfg['layout']['minimum_inner_clearance_mm'],geometry_guard=cfg['geometry_guard'],source_initial_field_reused=True)
  self.cache[self.key(self.x0)]=self.initial;self.best=self.initial
  for p in sorted((R/'evaluations').glob('*/fit_result.json')):
   row=json.loads(p.read_text(encoding='utf8'));self.cache[self.key(row['angles10_rad'])]=row
   if self.feasible(row) and row['J']<self.best['J']:self.best=row
  self.counter=len(list((R/'evaluations').iterdir()));self.watch=threading.Thread(target=self.monitor,daemon=True);self.watch.start()
 def key(self,x):return hashlib.sha256(np.round(np.asarray(x,dtype=float),12).tobytes()).hexdigest()[:16]
 def feasible(self,r):return r['mean_mT']>=self.floor*1000-1e-9 and r['minimum_gap_mm']>=.5-1e-8
 def emit(self,stage,**kw):
  with self.lock:
   self.stage=stage;self.last_numerical=utc();row=dict(utc=self.last_numerical,stage=stage,pid=os.getpid(),elapsed_s=time.monotonic()-self.started,iteration=self.iteration,gradient_evaluations=self.calls,FEM_evaluations=self.counter,best_mean_mT=self.best['mean_mT'],best_weighted_RMS_ppm=self.best['weighted_RMS_ppm'],best_margin_mT=self.best['mean_mT']-self.floor*1000,**kw)
   save(R/'status.json',row)
   with (R/'progress.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
   print(json.dumps(row),flush=True)
 def monitor(self):
  while not self.stop.wait(5):
   with self.lock:workers=dict(self.active);stage=self.stage;last=self.last_numerical
   states=[]
   for label,v in workers.items():
    p=Path(v['folder'])/'runs/state/status.json'
    try:states.append(dict(label=label,pid=v['pid'],status=json.loads(p.read_text(encoding='utf8')) if p.exists() else None))
    except (OSError,json.JSONDecodeError):pass
   save(R/'heartbeat.json',dict(heartbeat_utc=utc(),pid=os.getpid(),stage=stage,last_numerical_event_utc=last,elapsed_s=time.monotonic()-self.started,workers=states,available_memory_bytes=psutil.virtual_memory().available,note='Heartbeat alone is not numerical progress; inspect per-worker Newton timestamps/residuals'))
 def evaluate(self,x,label,settings=None):
  x=np.asarray(x,float);key=self.key(x);settings=settings or {}
  if not valid(self.template,x):raise ValueError('Invalid polygon geometry rejected before FEM')
  if not settings:
   with self.lock:
    if key in self.cache:return self.cache[key]
  with self.slots:
   if (R/'STOP').exists():raise PracticalStop('Explicit stop before new evaluation')
   assert psutil.virtual_memory().available>float(self.spec['memory_before_eval_gib'])*2**30
   with self.lock:
    if not settings and key in self.cache:return self.cache[key]
    self.counter+=1;folder=R/'evaluations'/f'eval_{self.counter:04d}_{key}_{label}';folder.mkdir(exist_ok=False)
   for n in ['config','runs','logs','tmp','cache']:(folder/n).mkdir()
   for name in ['forward3d.py','geometry3d.py','material_inverse.py','roi_objective.py','evaluate_candidate.py']:
    (folder/'code').mkdir(exist_ok=True);shutil.copy2(R/'code'/name,folder/'code'/name)
   shutil.copytree(R/'inputs_2d',folder/'inputs_2d');save(folder/'config/case3d.json',build(self.template,x,self.floor));save(folder/'request.json',dict(x_rad=x.tolist(),label=label,order=settings.get('order',4),scale=settings.get('scale',1.3),extent=settings.get('extent',480.),threads=int(self.spec['worker_threads'])))
   env=dict(os.environ);env.update(TMPDIR=str(folder/'tmp'),XDG_CACHE_HOME=str(folder/'cache'),PYTHONDONTWRITEBYTECODE='1');start=time.monotonic();peak=0
   with (folder/'logs/worker.log').open('x') as f:
    p=subprocess.Popen([sys.executable,'-u','-B',str(folder/'code/evaluate_candidate.py')],cwd=folder,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT)
    with self.lock:self.active[folder.name]=dict(pid=p.pid,folder=str(folder))
    try:
     while p.poll() is None:
      try:peak=max(peak,psutil.Process(p.pid).memory_info().rss)
      except psutil.NoSuchProcess:pass
      if time.monotonic()-start>float(self.spec['evaluation_timeout_s']) or peak>float(self.spec['max_worker_RSS_gib'])*2**30 or psutil.virtual_memory().available<float(self.spec['memory_reserve_gib'])*2**30:
       p.terminate();p.wait(timeout=30);raise RuntimeError('Evaluation resource guard '+str(folder))
      time.sleep(.5)
    finally:
     with self.lock:self.active.pop(folder.name,None)
   if p.returncode!=0:raise RuntimeError('Unconverged/failed field, not accepted: '+str(folder))
   row=json.loads((folder/'fit_result.json').read_text(encoding='utf8'));row.update(wall_s=time.monotonic()-start,peak_RSS_bytes=peak,label=label);save(folder/'fit_result.json',row)
   with self.lock:
    if not settings:self.cache[key]=row
    if not settings and self.feasible(row) and row['J']<self.best['J']:
     self.best=row;save(R/'results/best_feasible.json',row)
   self.emit('evaluation_complete',label=label,mean_mT=row['mean_mT'],weighted_RMS_ppm=row['weighted_RMS_ppm'],minimum_gap_mm=row['minimum_gap_mm'],wall_s=row['wall_s'])
   return row
 def gradient(self,x):
  k=self.key(x)
  if k in self.derivatives:return self.derivatives[k]
  center=self.evaluate(x,'center');self.emit('gradient_batch',center_mean_mT=center['mean_mT'],center_weighted_RMS_ppm=center['weighted_RMS_ppm'])
  points=[stencil(self.template,x,j,math.radians(self.spec['FD_step_deg'])) for j in range(10)]
  futures=[self.pool.submit(self.evaluate,p,f'fd{j}') for j,(p,h) in enumerate(points)]
  rows=[f.result() for f in futures];g=np.array([(r['J']-center['J'])/h for r,(_,h) in zip(rows,points)]);gm=np.array([(r['mean_mT']-center['mean_mT'])*.001/h for r,(_,h) in zip(rows,points)])
  self.calls+=1;result=(g,gm);self.derivatives[k]=result
  save(R/'results/last_gradient.json',dict(utc=utc(),x_rad=list(x),center=center,gradient_J_per_rad=g.tolist(),gradient_mean_T_per_rad=gm.tolist(),stencil_steps_deg=[math.degrees(h) for _,h in points],method='feasible one-sided two-point differences on independently converged remeshed fields; not strict stationarity certification'))
  self.emit('gradient_complete',center_mean_mT=center['mean_mT'],center_weighted_RMS_ppm=center['weighted_RMS_ppm'])
  return result
 def objective(self,x):
  if not valid(self.template,x):
   g=constraints(self.template,np.asarray(x));neg=np.minimum(g,0);j=constraint_jac(self.template,np.asarray(x));return 1000+1e5*float(neg@neg),2e5*neg@j
  c=self.evaluate(x,'center');g,_=self.gradient(x);return c['J']*self.scale,g*self.scale
 def objective_value(self,x):
  if not valid(self.template,x):
   neg=np.minimum(constraints(self.template,np.asarray(x)),0);return 1000+1e5*float(neg@neg)
  return self.evaluate(x,'linesearch')['J']*self.scale
 def objective_jac(self,x):
  if not valid(self.template,x):
   neg=np.minimum(constraints(self.template,np.asarray(x)),0);return 2e5*neg@constraint_jac(self.template,np.asarray(x))
  return self.gradient(x)[0]*self.scale
 def mean_constraint(self,x):
  if not valid(self.template,x):return -1.
  return self.evaluate(x,'mean_check')['mean_mT']/(self.floor*1000)-1
 def mean_jac(self,x):
  if not valid(self.template,x):return np.zeros(10)
  return self.gradient(x)[1]/self.floor
 def callback(self,x):
  self.iteration+=1
  if not valid(self.template,x):self.emit('rejected_infeasible_geometry_iterate');return
  c=self.evaluate(x,'accepted');self.history.append(dict(utc=utc(),iteration=self.iteration,mean_mT=c['mean_mT'],weighted_RMS_ppm=c['weighted_RMS_ppm'],minimum_gap_mm=c['minimum_gap_mm'],angles10_deg=c['angles10_deg'],best_J=self.best['J'],best_mean_mT=self.best['mean_mT'],mean_feasible=self.feasible(c)));save(R/'results/history.json',self.history);save(R/'results/checkpoint.json',c);self.emit('optimizer_iteration',mean_mT=c['mean_mT'],weighted_RMS_ppm=c['weighted_RMS_ppm'],outer_angle_deg=c['angles10_deg'][-1],minimum_gap_mm=c['minimum_gap_mm'])
  if self.iteration>=int(self.spec.get('benchmark_major_iterations',3)):raise PracticalStop('BENCHMARK_LIMIT: requested three major iterations; not convergence')
  if len(self.history)>=6 and (self.history[-6]['best_J']-self.best['J'])/self.history[-6]['best_J']<.001:raise PracticalStop('Practical stagnation: <0.1% J improvement over five accepted steps; strict KKT not certified')
 def optimize(self):
  save(R/'results/initial.json',self.initial);save(R/'results/best_feasible.json',self.best);self.emit('optimization_started',initial_mean_mT=self.initial['mean_mT'],initial_weighted_RMS_ppm=self.initial['weighted_RMS_ppm'],mean_floor_mT=self.floor*1000)
  start_x=np.array(self.best['angles10_rad']) if self.spec.get('resume_from_best',False) else self.x0.copy()
  unit=.1 # radians per scaled variable; changes optimizer conditioning, not physical bounds.
  physical=lambda z:start_x+unit*np.asarray(z)
  bounds=[((v-math.pi-start_x[i])/unit,(v+math.pi-start_x[i])/unit) for i,v in enumerate(self.x0[:9])]+[((LO-start_x[-1])/unit,(HI-start_x[-1])/unit)]
  cons=[{'type':'ineq','fun':lambda z:constraints(self.template,physical(z)),'jac':lambda z:constraint_jac(self.template,physical(z))*unit},{'type':'ineq','fun':lambda z:self.mean_constraint(physical(z)),'jac':lambda z:self.mean_jac(physical(z))*unit}]
  save(R/'results/phase_start.json',dict(utc=utc(),x_rad=start_x.tolist(),angle_scale_rad=unit,objective_and_gradient_evaluated_separately=True,physical_conditions_unchanged=True))
  objective_value_z,objective_jac_z=scaled_objective(self.objective_value,self.objective_jac,start_x,unit)
  try:
   res=minimize(objective_value_z,np.zeros(10),jac=objective_jac_z,method='SLSQP',bounds=bounds,constraints=cons,callback=lambda z:self.callback(physical(z)),options={'maxiter':self.spec['max_accepted_iterations'],'ftol':1e-5,'disp':True})
   reason=dict(reason=str(res.message),optimizer_success=bool(res.success),strict_KKT_certified=False)
  except PracticalStop as e:reason=dict(reason=str(e),optimizer_success=False,strict_KKT_certified=False)
  assert self.feasible(self.best) and self.best['J']<=self.initial['J']
  save(R/'results/selected_candidate.json',self.best);save(R/'results/optimization_result.json',dict(initial=self.initial,selected=self.best,termination=reason,iterations=self.iteration,gradient_evaluations=self.calls,unique_FEM_evaluations=self.counter,elapsed_s=time.monotonic()-self.started,scope='Constrained mean>=28mT; local practical solution, not global optimum'))
  self.emit('optimization_complete',termination=reason)
 def close(self):self.pool.shutdown(wait=True);self.stop.set();self.watch.join()
if __name__=='__main__':
 s=Search()
 try:s.optimize()
 except BaseException as e:
  save(R/'results/failure.json',dict(utc=utc(),error=repr(e),traceback=traceback.format_exc()));s.emit('failed',error=repr(e));raise
 finally:s.close()
