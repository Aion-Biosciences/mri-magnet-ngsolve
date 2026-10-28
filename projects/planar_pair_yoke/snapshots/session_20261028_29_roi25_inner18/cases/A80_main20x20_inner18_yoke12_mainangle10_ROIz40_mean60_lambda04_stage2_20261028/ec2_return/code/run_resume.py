"""Nine inner mirror-pair shape adjoints plus one remeshed main-angle derivative."""
import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
import json,time,sys,subprocess,shutil,argparse,math
from pathlib import Path
import numpy as np,psutil
from scipy.optimize import minimize,nnls
from outer_geometry import derive,physical,reduced,LO,HI,constraints as geometry_constraints,constraint_jac
from telemetry import ROOT,atomic_json,emit,status,utc
from progress_events import notice,evaluation
CFG=json.loads((ROOT/'config/case.json').read_text())
FLOOR=CFG['mean_floor_rule']['fixed_floor_T'];assert FLOOR==.06
def start_worker(folder,x,label,gradient=False,threads=24,h=.65,L=960):
 folder.mkdir(parents=True,exist_ok=False)
 for d in ['config','results','logs','meshes','checkpoints','tmp','cache']:(folder/d).mkdir()
 shutil.copytree(ROOT/'code',folder/'code')
 c=derive(CFG,math.degrees(x[-1]),np.rad2deg(physical(x,CFG)).tolist());atomic_json(folder/'config/case.json',c)
 atomic_json(folder/'request.json',{'label':label,'angles_rad':physical(x,CFG).tolist(),'gradient':gradient,'h_factor':h,'L_mm':L,'mesh_path':str(ROOT/'migration/reference_meshes'/folder.name/'mesh.vol') if label.startswith('consistency') else None})
 env=dict(os.environ);env.update(NGS_THREADS=str(threads),TMPDIR=str(folder/'tmp'),TEMP=str(folder/'tmp'),TMP=str(folder/'tmp'),XDG_CACHE_HOME=str(folder/'cache'),PYTHONDONTWRITEBYTECODE='1')
 with (folder/'logs/worker.log').open('x',encoding='utf8') as log:
  p=subprocess.Popen([sys.executable,'-u','-B',str(folder/'code/worker_ten.py')],cwd=folder,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
 atomic_json(folder/'job.json',{'pid':p.pid,'started_utc':utc(),'label':label,'threads':threads,'BLAS_threads':1})
 return (p,folder,time.monotonic())
def finish(jobs):
 seen={};last_scan=0
 try:
  while any(p.poll() is None for p,d,t in jobs):
   for p,d,t in jobs:
    if p.poll() not in [None,0]:raise RuntimeError('Worker failed '+str(d)+' code '+str(p.returncode))
    if p.poll() is None and (time.monotonic()-t>1800 or psutil.Process(p.pid).memory_info().rss>15*2**30):raise RuntimeError('Worker timeout/memory guard '+str(d))
   if psutil.virtual_memory().available<6*2**30:raise RuntimeError('Available memory below6GiB')
   if time.monotonic()-last_scan>5:
    last_scan=time.monotonic()
    for p,d,t in jobs:
     path=d/'status.json'
     if path.exists():
      try:s=json.loads(path.read_text())
      except (PermissionError,json.JSONDecodeError):continue
      if s.get('utc')!=seen.get(str(d)):
       seen[str(d)]=s.get('utc')
       notice('solver_iteration',substage='parallel_worker_'+d.name,worker_folder=str(d),worker_pid=p.pid,worker_state_utc=s.get('utc'),Newton_iteration=s.get('Newton_iteration'),relative_residual=s.get('relative_residual'))
   time.sleep(.5)
 finally:
  for p,d,t in jobs:
   if p.poll() is None:p.terminate()
 for p,d,t in jobs:
  if p.returncode:raise RuntimeError('Worker failed '+str(d))
  atomic_json(d/'finished.json',{'utc':utc(),'exit_code':p.returncode})
 return [json.loads((d/'state/result.json').read_text()) for p,d,t in jobs]
def valid(x):
 return LO-1e-12<=x[-1]<=HI+1e-12 and float(min(geometry_constraints(CFG,x)))>=-1e-8
def stencil(x,h):
 a=x[-1]
 for shrink in range(10):
  for nodes in [[a-h,a,a+h],[a,a+h,a+2*h],[a-2*h,a-h,a]]:
   ys=[np.r_[x[:-1],b] for b in nodes]
   if all(valid(y) for y in ys):return nodes,h
  h/=2
 raise RuntimeError('No feasible outer-angle derivative stencil; no invalid-geometry FEM started')
def fd_weights(nodes,alpha):
 d=np.array(nodes)-alpha;return np.linalg.solve(np.vstack([d**k for k in range(3)]),[0.,1.,0.])
def batch(x,label,h_deg=.1):
 x=np.array(x);assert valid(x);D=ROOT/'batches'/label;D.mkdir(parents=True,exist_ok=False)
 nodes,h=stencil(x,math.radians(h_deg));jobs=[]
 notice('evaluation_started',evaluation=label,label=label)
 for i,a in enumerate(nodes):
  central=abs(a-x[-1])<1e-13;y=x.copy();y[-1]=a
  jobs.append(start_worker(D/('center' if central else 'outer_'+str(i)),y,label+('_center' if central else '_outer_'+str(i)),central,24))
 atomic_json(ROOT/'active_batch.json',{'label':label,'started_utc':utc(),'workers':[str(d) for p,d,t in jobs],'status':'running'})
 rows=finish(jobs);center_idx=int(np.argmin(abs(np.array(nodes)-x[-1])));rec=rows[center_idx];w=fd_weights(nodes,x[-1])
 fd=float(w@np.array([r['weighted_objective'] for r in rows]));fm=float(w@np.array([r['mean_B_T'] for r in rows]))
 g=np.r_[reduced(rec['gradient_per_rad'],CFG),fd];mg=np.r_[reduced(rec['timing_s']['mean_gradient_per_rad'],CFG),fm]
 r={'x_rad':x.tolist(),'pair_angles_rad':x[:9].tolist(),'outer_angle_deg':math.degrees(x[-1]),'J':rec['weighted_objective'],'gradient':g.tolist(),'mean_gradient':mg.tolist(),'record':rec,'central_folder':str(D/'center'),'fd':{'half_step_deg':math.degrees(h),'angles_deg':np.rad2deg(nodes).tolist(),'weights_per_rad':w.tolist(),'objective_derivative_per_rad':fd,'mean_derivative_T_per_rad':fm,'rows':[{k:q[k] for k in ['weighted_objective','mean_B_T','weighted_RMS_ppm','ndof']} for q in rows]}}
 atomic_json(D/'batch_result.json',r);atomic_json(ROOT/'active_batch.json',{'label':label,'finished_utc':utc(),'status':'completed','workers':[]})
 emit('batch_complete',label=label,mean_mT=rec['mean_B_T']*1000,weighted_RMS_ppm=rec['weighted_RMS_ppm'],outer_deg=r['outer_angle_deg'])
 return r
def report(r,best,n,cached=False):
 rec=dict(r['record'],mean_field_feasible=r['record']['mean_feasible'],strength_constraints_passed=True)
 br=None if best is None else dict(best['record'],mean_field_feasible=True,strength_constraints_passed=True)
 evaluation(rec,br,FLOOR,cached=cached,evaluation_count=n)
def initial():
 a=np.deg2rad(CFG['angles']['initial_deg_left_to_right']);x=np.r_[a[[p['right_index_0based'] for p in CFG['symmetry']['pairs']]],math.radians(CFG['outer_angle']['initial_deg'])]
 first=batch(x,'initial');r=first['record'];atomic_json(ROOT/'results/initial_candidate.json',first);atomic_json(ROOT/'results/initial.json',r)
 report(first,first if r['mean_feasible'] else None,0)
 emit('initial_complete',mean_mT=r['mean_B_T']*1000,center_mT=r['center_Bmag_T']*1000,weighted_RMS_ppm=r['weighted_RMS_ppm'],outer_deg=first['outer_angle_deg'])
class PracticalStop(Exception):pass
def optimize_scaled():
 ini=json.loads((ROOT/'results/initial_candidate.json').read_text());seed=json.loads((ROOT/'results/best_feasible.json').read_text());x=np.array(seed['x_rad']);scale=1/ini['J'];best=seed;calls=max([int(p.name.split('_')[-1]) for p in (ROOT/'batches').glob('scaled_*')]+[20]);history=json.loads((ROOT/'results/history.json').read_text());iteration=max([r['iteration'] for r in history]+[0]);cache={x.tobytes():seed};started=time.monotonic();completed=[]
 if best:atomic_json(ROOT/'results/best_feasible.json',best)
 def evaluate(y):
  nonlocal calls,best
  y=np.asarray(y,dtype=float);k=y.tobytes()
  if k not in cache:
   if (ROOT/'STOP_SCALED').exists():raise PracticalStop('STOP_REQUESTED')
   calls+=1;r=batch(y,f'scaled_{calls:04d}');cache[k]=r
   if r['record']['mean_feasible'] and (best is None or r['J']<best['J']):best=r;atomic_json(ROOT/'results/best_feasible.json',best)
   report(r,best,calls);completed.append(r)
   if len(completed)>=6 and all(q['record']['mean_feasible'] for q in completed[-6:]):
    last=completed[-6:]
    if (last[0]['J']-min(q['J'] for q in last))/last[0]['J']<.001 and max(q['outer_angle_deg'] for q in last)-min(q['outer_angle_deg'] for q in last)<1e-7:
     raise PracticalStop('PRACTICAL_STAGNATION: <0.1% objective improvement over six completed feasible evaluations at unchanged outer angle; strict KKT not certified')
  return cache[k]
 def extension(y):
  k=min(cache,key=lambda k:np.linalg.norm(np.frombuffer(k,dtype=float)-y));return cache[k],y-np.frombuffer(k,dtype=float)
 def gap(y):return geometry_constraints(CFG,y)
 def gj(y):return constraint_jac(CFG,y)
 def fun(y):
  gg=gap(y)
  if min(gg)<-1e-8:
   r,d=extension(y);bad=np.minimum(gg,0);return (r['J']+np.array(r['gradient'])@d)*scale+.5*(d@d)/(S*S)+100*(bad@bad),np.array(r['gradient'])*scale+d/(S*S)+200*gj(y).T@bad
  r=evaluate(y);return r['J']*scale,np.array(r['gradient'])*scale
 def con(y):
  if min(gap(y))<-1e-8:
   r,d=extension(y);return (r['record']['mean_B_T']+np.array(r['mean_gradient'])@d)/FLOOR-1
  return evaluate(y)['record']['mean_B_T']/FLOOR-1
 def jac(y):return np.array(extension(y)[0]['mean_gradient'] if min(gap(y))<-1e-8 else evaluate(y)['mean_gradient'])/FLOOR
 def cb(y):
  nonlocal iteration,x
  if min(gap(y))<-1e-8:emit('geometric_trial_rejected',minimum_gap_mm=float(min(gap(y))+.5),FEM_evaluated=False);return
  x=np.array(y);r=evaluate(x);m=r['record'];iteration+=1
  row={'utc':utc(),'iteration':iteration,'calls':calls,'weighted_RMS_ppm':m['weighted_RMS_ppm'],'mean_mT':m['mean_B_T']*1000,'mean_margin_mT':m['mean_margin_T']*1000,'feasible':m['mean_feasible'],'angles10_deg':np.rad2deg(x).tolist(),'J':r['J'],'minimum_gap_mm':m['layout']['minimum_inner_clearance_mm']}
  history.append(row);atomic_json(ROOT/'results/history.json',history);atomic_json(ROOT/'checkpoints/last_accepted.json',r);emit('optimizer_iteration',**row)
  if iteration>=24:
   feas=[r for r in history[-13:] if r['feasible']]
   if len(feas)>=8 and abs(feas[0]['J']-min(r['J'] for r in feas))/feas[0]['J']<.001:raise PracticalStop('PRACTICAL_STAGNATION: <0.1% objective change over12 accepted iterations')
  if time.monotonic()-started>5400:raise PracticalStop('5400s safety guard; not convergence')
 try:
  xref=x.copy();S=math.radians(10.)
  def sf(y):
   value,gradient=fun(xref+S*np.asarray(y));return value,S*gradient
  res=minimize(sf,np.zeros(10),jac=True,method='SLSQP',bounds=[(None,None)]*9+[((LO-xref[-1])/S,(HI-xref[-1])/S)],constraints=[dict(type='ineq',fun=lambda y:con(xref+S*y),jac=lambda y:S*jac(xref+S*y)),dict(type='ineq',fun=lambda y:gap(xref+S*y),jac=lambda y:S*gj(xref+S*y))],callback=lambda y:cb(xref+S*y),options={'ftol':1e-8,'maxiter':80,'disp':False})
  stop={'reason':str(res.message),'SLSQP_success':bool(res.success),'strict_KKT_passed':False,'note':'Outer derivative finite difference; actual selected-point stationarity recorded separately.'}
 except PracticalStop as e:stop={'reason':str(e),'strict_KKT_passed':False}
 assert best is not None and best['record']['mean_feasible'],'No feasible point; physical mean floor unchanged'
 assert not ini['record']['mean_feasible'] or best['J']<=ini['J']
 atomic_json(ROOT/'results/selected_candidate.json',best);atomic_json(ROOT/'results/optimization_result.json',{'utc':utc(),'iterations':iteration,'evaluations':calls,'termination':stop,'selected':best,'initial_weighted_RMS_ppm':ini['record']['weighted_RMS_ppm'],'elapsed_s':time.monotonic()-started})
 emit('optimization_complete',iterations=iteration,outer_deg=best['outer_angle_deg'],mean_mT=best['record']['mean_B_T']*1000,weighted_RMS_ppm=best['record']['weighted_RMS_ppm'],termination=stop)
def validate():
 best=json.loads((ROOT/'results/selected_candidate.json').read_text());x=np.array(best['x_rad'])
 jobs=[start_worker(ROOT/'final_checks'/label,x,'validation_'+label,False,24,h,L) for label,h,L in [('cold',.65,960),('fine',.5,960),('outer',.65,1920)]]
 atomic_json(ROOT/'active_batch.json',{'label':'independent_validation','started_utc':utc(),'status':'running','workers':[str(d) for p,d,t in jobs]})
 rows=finish(jobs);atomic_json(ROOT/'results/independent_validation.json',dict(zip(['cold','fine','outer'],rows)))
 assert all(r['mean_feasible'] for r in rows),'Mean lower bound failed independent validation'
 atomic_json(ROOT/'active_batch.json',{'label':'independent_validation','finished_utc':utc(),'status':'completed','workers':[]})
 notice('validation_complete',means_mT=[r['mean_B_T']*1000 for r in rows]);emit('independent_validation_complete',means_mT=[r['mean_B_T']*1000 for r in rows])
if __name__=='__main__':
 raise RuntimeError('Use run_ec2.py: consistency verification is required first')
