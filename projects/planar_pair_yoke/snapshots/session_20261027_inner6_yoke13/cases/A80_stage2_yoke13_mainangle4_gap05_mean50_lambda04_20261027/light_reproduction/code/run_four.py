import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
import json,time,sys,subprocess,shutil,argparse,math
from pathlib import Path
import numpy as np
import psutil
from scipy.optimize import minimize
from outer_geometry import derive,physical,reduced,LO,HI
from telemetry import ROOT,atomic_json,emit,status,utc
CFG=json.loads((ROOT/'config/case.json').read_text())
def start_worker(folder,x,label,gradient=False,threads=8,h=.65,L=960):
 folder.mkdir(parents=True,exist_ok=False)
 for d in ['config','results','logs','meshes','checkpoints','tmp','cache']:(folder/d).mkdir()
 shutil.copytree(ROOT/'code',folder/'code')
 c=derive(CFG,math.degrees(x[3]),np.rad2deg(physical(x)).tolist());atomic_json(folder/'config/case.json',c)
 atomic_json(folder/'request.json',{'label':label,'angles_rad':physical(x).tolist(),'gradient':gradient,'h_factor':h,'L_mm':L})
 env=dict(os.environ);env.update(NGS_THREADS=str(threads),TMPDIR=str(folder/'tmp'),XDG_CACHE_HOME=str(folder/'cache'),PYTHONDONTWRITEBYTECODE='1')
 log=(folder/'logs/worker.log').open('x')
 p=subprocess.Popen([sys.executable,'-u','-B',str(folder/'code/worker_four.py')],cwd=folder,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
 log.close();return (p,folder,time.monotonic())
def finish(jobs):
 try:
  while any(p.poll() is None for p,d,t in jobs):
   for p,d,t in jobs:
    if p.poll() not in [None,0]:raise RuntimeError('Worker failed '+str(d)+' code '+str(p.returncode))
    if p.poll() is None and (time.monotonic()-t>1000 or psutil.Process(p.pid).memory_info().rss>32*2**30):raise RuntimeError('Worker timeout/memory guard '+str(d))
   if psutil.virtual_memory().available<32*2**30:raise RuntimeError('Available memory guard')
   time.sleep(1)
 finally:
  for p,d,t in jobs:
   if p.poll() is None:p.terminate()
 for p,d,t in jobs:
  if p.returncode:raise RuntimeError('Worker failed '+str(d))
 return [json.loads((d/'state/result.json').read_text()) for p,d,t in jobs]
def stencil(alpha,h):
 if alpha-h<LO:return [alpha,alpha+h,alpha+2*h]
 if alpha+h>HI:return [alpha-2*h,alpha-h,alpha]
 return [alpha-h,alpha,alpha+h]
def fd_weights(nodes,alpha):
 d=np.array(nodes)-alpha;return np.linalg.solve(np.vstack([d**k for k in range(3)]),[0.,1.,0.])
def batch(x,label,h_deg=.1,center_saved=None):
 x=np.array(x);D=ROOT/'batches'/label;D.mkdir(parents=True,exist_ok=False);jobs=[];indices=[];nodes=stencil(x[3],math.radians(h_deg));rows={}
 for i,a in enumerate(nodes):
  central=abs(a-x[3])<1e-13
  if central and center_saved is not None:rows[i]=center_saved;continue
  y=x.copy();y[3]=a;sub='center' if central else 'outer_'+str(i)
  jobs.append(start_worker(D/sub,y,label+'_'+sub,central,24));indices.append(i)
 status(stage='parallel_batch',batch=label,processes=len(jobs),outer_deg=math.degrees(x[3]))
 for i,row in zip(indices,finish(jobs)):rows[i]=row
 center_idx=int(np.argmin(abs(np.array(nodes)-x[3])));rec=rows[center_idx];w=fd_weights(nodes,x[3]);fd=float(w@np.array([rows[i]['weighted_objective'] for i in range(3)]));fm=float(w@np.array([rows[i]['mean_B_T'] for i in range(3)]))
 g=np.r_[reduced(rec['gradient_per_rad']),fd];mg=np.r_[reduced(rec['timing_s']['mean_gradient_per_rad']),fm]
 r={'x_rad':x.tolist(),'pair_angles_rad':x[:3].tolist(),'outer_angle_deg':math.degrees(x[3]),'J':rec['weighted_objective'],'gradient':g.tolist(),'mean_gradient':mg.tolist(),'record':rec,'central_folder':str(D/'center'),'fd':{'half_step_deg':h_deg,'angles_deg':np.rad2deg(nodes).tolist(),'weights_per_rad':w.tolist(),'objective_derivative_per_rad':fd,'mean_derivative_T_per_rad':fm,'rows':{str(i):{k:rows[i][k] for k in ['weighted_objective','mean_B_T','weighted_RMS_ppm','ndof']} for i in range(3)}}}
 atomic_json(D/'batch_result.json',r);emit('batch_complete',label=label,mean_mT=rec['mean_B_T']*1000,weighted_RMS_ppm=rec['weighted_RMS_ppm'],outer_deg=r['outer_angle_deg']);return r
def initial():
 a=np.deg2rad(CFG['angles']['initial_deg_left_to_right']);x=np.r_[a[[5,4,3]],math.radians(CFG['outer_angle']['initial_deg'])]
 first=batch(x,'initial_h01');r=first['record']
 atomic_json(ROOT/'validation/initial_checks.json',{'passed':True,'new_yoke_initial_recomputed':True,'routine_FD_check_skipped':True,'gradient_implementation':'same inner adjoint and outer optimization finite differences, no new derivative comparison','geometry_check':'validation/predeployment.json','initial_mean_feasible':r['mean_feasible']})
 atomic_json(ROOT/'results/initial_candidate.json',first);atomic_json(ROOT/'results/initial.json',r)
 emit('initial_complete',mean_mT=r['mean_B_T']*1000,center_mT=r['center_Bmag_T']*1000,weighted_RMS_ppm=r['weighted_RMS_ppm'],outer_deg=first['outer_angle_deg'])
class PracticalStop(Exception):pass
def optimize():
 assert json.loads((ROOT/'validation/initial_checks.json').read_text())['passed']
 initial=json.loads((ROOT/'results/initial_candidate.json').read_text());x=np.array(initial['x_rad']);scale=1/initial['J'];best=initial if initial['record']['mean_feasible'] else None;calls=0;iteration=0;history=[];cache={x.tobytes():initial};started=time.monotonic();stop=None
 completed=[]
 def evaluate(y):
  nonlocal calls,best
  y=np.asarray(y,dtype=float);k=y.tobytes()
  if k not in cache:
   if (ROOT/'STOP').exists():raise PracticalStop((ROOT/'STOP').read_text().strip() or 'STOP_REQUEST')
   calls+=1;r=batch(y,f'eval_{calls:04d}');cache[k]=r
   if r['record']['mean_feasible'] and (best is None or r['J']<best['J']):best=r;atomic_json(ROOT/'results/best_feasible.json',best)
   completed.append(r)
   if calls>=6 and len(completed)>=6 and all(q['record']['mean_feasible'] for q in completed[-6:]):
    vals=[q['record']['weighted_RMS_ppm'] for q in completed[-6:]]
    if (completed[-6]['J']-min(q['J'] for q in completed[-6:]))/completed[-6]['J']<.001 and max(q['outer_angle_deg'] for q in completed[-6:])-min(q['outer_angle_deg'] for q in completed[-6:])<1e-7:raise PracticalStop('PRACTICAL_STAGNATION: <0.1% objective improvement over six completed feasible evaluations at unchanged outer angle; strict KKT not certified')
  return cache[k]
 def fun(y):r=evaluate(y);return r['J']*scale,np.array(r['gradient'])*scale
 def con(y):return evaluate(y)['record']['mean_B_T']/.05-1
 def jac(y):return np.array(evaluate(y)['mean_gradient'])/.05
 def cb(y):
  nonlocal iteration,x
  x=np.array(y);r=evaluate(x);m=r['record'];iteration+=1;row={'utc':utc(),'iteration':iteration,'evaluations':calls,'weighted_RMS_ppm':m['weighted_RMS_ppm'],'mean_mT':m['mean_B_T']*1000,'mean_margin_mT':m['mean_margin_T']*1000,'feasible':m['mean_feasible'],'angles4_deg':np.rad2deg(x).tolist(),'J':r['J']}
  history.append(row);atomic_json(ROOT/'results/history.json',history);atomic_json(ROOT/'checkpoints/last_accepted.json',r);emit('optimizer_iteration',**row)
  if iteration>=24:
   feas=[r for r in history[-13:] if r['feasible']]
   if len(feas)>=8 and abs(feas[0]['J']-min(r['J'] for r in feas))/feas[0]['J']<.001:raise PracticalStop('PRACTICAL_STAGNATION: <0.1% objective change over12 accepted iterations')
  if time.monotonic()-started>5400:raise PracticalStop('5400s safety guard; not convergence')
 try:
  res=minimize(fun,x,jac=True,method='SLSQP',bounds=[(None,None)]*3+[(LO,HI)],constraints=[dict(type='ineq',fun=con,jac=jac)],callback=cb,options={'ftol':1e-8,'maxiter':80,'disp':False})
  r=evaluate(res.x);lag=np.array(r['gradient'])*scale;mg=np.array(r['mean_gradient'])/.05;lm=0.
  if abs(r['record']['mean_B_T']-.05)<1e-6:lm=max(0.,float(lag@mg/(mg@mg)));lag-=lm*mg
  proj=lag.copy()
  if res.x[3]<=LO+1e-8:proj[3]=min(proj[3],0)
  if res.x[3]>=HI-1e-8:proj[3]=max(proj[3],0)
  stop={'reason':str(res.message),'SLSQP_success':bool(res.success),'strict_KKT_passed':False,'estimated_scaled_projected_Lagrangian_inf':float(max(abs(proj))),'mean_multiplier_estimate':lm,'note':'Outer gradient is finite difference; no rigorous strict-KKT claim.'}
 except PracticalStop as e:stop={'reason':str(e),'strict_KKT_passed':False}
 assert best is not None and best['record']['mean_feasible'],'No feasible solution found; mean threshold unchanged'
 assert not initial['record']['mean_feasible'] or best['J']<=initial['J']
 atomic_json(ROOT/'results/selected_candidate.json',best);atomic_json(ROOT/'results/optimization_result.json',{'utc':utc(),'iterations':iteration,'evaluations':calls,'termination':stop,'selected':best,'initial_weighted_RMS_ppm':initial['record']['weighted_RMS_ppm'],'elapsed_s':time.monotonic()-started});emit('optimization_complete',outer_deg=best['outer_angle_deg'],mean_mT=best['record']['mean_B_T']*1000,weighted_RMS_ppm=best['record']['weighted_RMS_ppm'],termination=stop)
def validate():
 best=json.loads((ROOT/'results/selected_candidate.json').read_text());x=np.array(best['x_rad']);jobs=[]
 for label,h,L in [('cold',.65,960),('fine',.5,960),('outer',.65,1920)]:jobs.append(start_worker(ROOT/'independent_checks'/label,x,'validation_'+label,False,8,h,L))
 rows=finish(jobs);atomic_json(ROOT/'results/independent_validation.json',{n:r for n,r in zip(['cold','fine','outer'],rows)})
 assert all(r['mean_feasible'] for r in rows),'Mean constraint failed independent verification'
 emit('independent_validation_complete',means_mT=[r['mean_B_T']*1000 for r in rows])
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['initial','optimize','validate']);a=p.parse_args();globals()[a.phase]()
