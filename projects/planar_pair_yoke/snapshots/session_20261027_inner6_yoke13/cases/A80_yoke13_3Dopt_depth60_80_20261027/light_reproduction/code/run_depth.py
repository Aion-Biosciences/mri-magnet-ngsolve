import os
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
from pathlib import Path
import sys,json,time,math,hashlib,shutil,subprocess,threading,datetime,argparse
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import psutil
from scipy.optimize import minimize
from outer_geometry import derive,physical,LO,HI
from case_spec import layout
R=Path(__file__).resolve().parents[1]
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def save(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(v,indent=2,allow_nan=False));os.replace(t,p)
class PracticalStop(Exception):pass
class Search:
 def __init__(self,depth):
  self.depth=depth;self.D=R/f'depth{depth}';self.D.mkdir(exist_ok=True)
  for n in ['evaluations','results','logs','tmp','cache']:(self.D/n).mkdir(exist_ok=True)
  self.cfg=json.loads((R/'config/source_2d.json').read_text());self.spec=json.loads((R/'config/experiment.json').read_text());self.x0=np.array(self.spec['initial_x_rad']);self.cache={};self.lock=threading.Lock();self.pool=ThreadPoolExecutor(max_workers=4)
  for p in (self.D/'evaluations').glob('*/fit_result.json'):
   v=json.loads(p.read_text());self.cache[self.key(v['angles4_rad'])]=v
  self.counter=len(list((self.D/'evaluations').iterdir()));self.calls=0;self.records=[];self.best=None;self.started=time.monotonic()
 def key(self,x):return hashlib.sha256(np.round(np.asarray(x),12).tobytes()).hexdigest()[:16]
 def config(self,x):
  c=derive(self.cfg,math.degrees(x[3]),np.rad2deg(physical(x)).tolist());br=4*math.pi*1e-7*c['magnet']['mur']*c['magnet']['Hc_A_m'];magnets={}
  for name,v in [('mag_left',c['magnet']['main_left_direction_xz']),('mag_right',c['magnet']['main_right_direction_xz'])]:magnets[name]={'Br_xyz_T':[br*v[0],0.,br*v[1]]}
  for i,a in enumerate(physical(x)):magnets['mag_inner_'+str(i)]={'Br_xyz_T':[br*math.cos(a),0.,br*math.sin(a)]}
  return {'depth_mm':self.depth,'layout':layout(c,np.rad2deg(physical(x)).tolist()),'mur':c['magnet']['mur'],'magnets':magnets,'steel':c['steel'],'ROI':c['ROI'],'mean_field_lower_bound_T':None,'ROI_definition':'central y0 reference ellipse; no3DvolumeROI','outer_angle_deg':math.degrees(x[3]),'source_2d_case':self.spec['source_2d_case']}
 def evaluate(self,x,label):
  x=np.array(x,dtype=float);key=self.key(x)
  with self.lock:
   if key in self.cache:return self.cache[key]
   self.counter+=1;folder=self.D/'evaluations'/f'eval_{self.counter:04d}_{key}';folder.mkdir(exist_ok=False)
  if (R/'STOP').exists():raise PracticalStop('Explicit stop request before next evaluation')
  assert psutil.virtual_memory().available>48*2**30
  for n in ['config','runs','logs','tmp','cache']:(folder/n).mkdir()
  shutil.copytree(R/'code',folder/'code');shutil.copytree(R/'inputs_2d',folder/'inputs_2d')
  save(folder/'config/case3d.json',self.config(x));save(folder/'request.json',{'x_rad':x.tolist(),'label':label,'order':4,'scale':1.3,'extent':480.,'threads':8})
  env=dict(os.environ);env.update(TMPDIR=str(folder/'tmp'),XDG_CACHE_HOME=str(folder/'cache'),PYTHONDONTWRITEBYTECODE='1')
  start=time.monotonic();peak=0
  with (folder/'logs/worker.log').open('x') as f:
   p=subprocess.Popen([sys.executable,'-u','-B',str(folder/'code/evaluate_candidate.py')],cwd=folder,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT)
   while p.poll() is None:
    try:peak=max(peak,psutil.Process(p.pid).memory_info().rss)
    except psutil.NoSuchProcess:pass
    if time.monotonic()-start>900 or peak>32*2**30 or psutil.virtual_memory().available<32*2**30:
     p.terminate();p.wait(timeout=30);raise RuntimeError('3D evaluation time/memory guard '+str(folder))
    time.sleep(.5)
  if p.returncode!=0:raise RuntimeError('3D evaluation failed '+str(folder))
  rec=json.loads((folder/'fit_result.json').read_text());rec.update(wall_s=time.monotonic()-start,peak_RSS_bytes=peak,label=label,utc=now());save(folder/'fit_result.json',rec)
  with self.lock:self.cache[key]=rec
  print(json.dumps({'event':'evaluation_complete','depth':self.depth,'label':label,'weighted_RMS_ppm':rec['weighted_RMS_ppm'],'mean_mT':rec['mean_mT'],'angles4_deg':rec['angles4_deg'],'wall_s':rec['wall_s'],'utc':now()}),flush=True)
  return rec
 def points(self,x,h=math.radians(1.)):
  tasks=[];nodes=[]
  for j in range(4):
   vals=[x[j]-h,x[j],x[j]+h]
   if j==3 and x[j]-h<LO:vals=[x[j],x[j]+h,x[j]+2*h]
   if j==3 and x[j]+h>HI:vals=[x[j]-2*h,x[j]-h,x[j]]
   nodes.append(vals)
   for v in vals:
    if abs(v-x[j])<1e-13:continue
    y=x.copy();y[j]=v;tasks.append((j,v,self.pool.submit(self.evaluate,y,f'FD_axis{j}_h{math.degrees(h):g}')))
  results={};
  for j,v,f in tasks:results[j,v]=f.result()
  return nodes,results
 def gradient(self,x,center,h=math.radians(1.)):
  nodes,rows=self.points(x,h);g=[]
  for j,vals in enumerate(nodes):
   d=np.array(vals)-x[j];w=np.linalg.solve(np.vstack([d**k for k in range(3)]),[0.,1.,0.]);f=[center['J'] if abs(v-x[j])<1e-13 else rows[j,v]['J'] for v in vals];g.append(float(w@f))
  return np.array(g),list(rows.values())
 def diagnose(self):
  c=self.evaluate(self.x0,'initial');g,rows=self.gradient(self.x0,c);pg=g.copy()
  if self.x0[3]>=HI-1e-8:pg[3]=max(0,pg[3])
  if self.x0[3]<=LO+1e-8:pg[3]=min(0,pg[3])
  j=int(np.argmax(abs(pg)));h=math.radians(.5);cases=[]
  for sign in [-1,1]:
   x=self.x0.copy();x[j]=np.clip(x[j]+sign*h,LO,HI) if j==3 else x[j]+sign*h;cases.append(self.pool.submit(self.evaluate,x,'half_step_confirmation'))
  half=[f.result() for f in cases];slope=(half[1]['J']-half[0]['J'])/(half[1]['angles4_rad'][j]-half[0]['angles4_rad'][j]);best=min([c]+rows+half,key=lambda r:r['J']);gain=c['weighted_RMS_ppm']-best['weighted_RMS_ppm'];noise=self.spec['baseline_mesh_difference_RMS_ppm'][str(self.depth)];threshold=max(10.,5*noise)
  ref=self.spec['baseline_p4'][str(self.depth)];drift=c['weighted_RMS_ppm']-ref['weighted_RMS_ppm'];noise=max(noise,abs(drift));threshold=max(10.,5*noise)
  sign_consistent=g[j]*slope>0;rel=float(abs(g[j]-slope)/max(abs(g[j]),abs(slope),1e-20));report={'utc':now(),'initial':c,'gradient_per_rad':g.tolist(),'half_step_axis':j,'half_step_slope':slope,'h1_vs_h05_relative_difference':rel,'direction_sign_consistent':bool(sign_consistent),'best_trial':best,'weighted_RMS_gain_ppm':gain,'mesh_noise_reference_ppm':noise,'required_resolved_gain_ppm':threshold,'improvement_resolved':bool(gain>threshold and sign_consistent and rel<.25),'baseline_reproduction_weighted_RMS_difference_ppm':drift,'baseline_reproduction_mean_difference_mT':c['mean_mT']-ref['mean_mT'],'no_mean_constraint_in3D':True,'elapsed_s':time.monotonic()-self.started}
  save(self.D/'results/diagnostic.json',report);save(self.D/'results/initial.json',c);save(self.D/'results/best_trial.json',best);print(json.dumps({'event':'diagnostic_complete','depth':self.depth,'gain_ppm':gain,'resolved':report['improvement_resolved'],'mean_mT':best['mean_mT']}),flush=True)
 def optimize(self):
  diag=json.loads((self.D/'results/diagnostic.json').read_text());assert diag['improvement_resolved']
  initial=diag['initial'];self.best=min([initial,diag['best_trial']],key=lambda r:r['J']);history=[];evaluated={};iters=0;start=time.monotonic();scale=1/initial['J'];status=None
  def fg(x):
   k=self.key(x)
   if k in evaluated:return evaluated[k]
   c=self.evaluate(x,'optimizer_center');g,stencil_rows=self.gradient(np.array(x),c);self.calls+=1
   trial_best=min([c]+stencil_rows,key=lambda r:r['J'])
   if trial_best['J']<self.best['J']:self.best=trial_best;save(self.D/'results/best.json',self.best)
   evaluated[k]=(c['J']*scale,g*scale);save(self.D/'results/last_evaluation.json',{'center':c,'gradient_per_rad':g.tolist(),'scaled_gradient':(g*scale).tolist(),'calls':self.calls})
   if (R/'STOP').exists():raise PracticalStop('Explicit stop request after completed gradient batch')
   if time.monotonic()-start>10800:raise PracticalStop('3h time guard; not convergence')
   return evaluated[k]
  def cb(x):
   nonlocal iters
   iters+=1;c=self.evaluate(x,'accepted');history.append({'utc':now(),'iteration':iters,'gradient_evaluations':self.calls,'weighted_RMS_ppm':c['weighted_RMS_ppm'],'mean_mT':c['mean_mT'],'angles4_deg':c['angles4_deg'],'best_J':self.best['J']});save(self.D/'results/history.json',history);save(self.D/'results/checkpoint.json',c)
   print(json.dumps({'event':'optimizer_iteration','depth':self.depth,**history[-1]}),flush=True)
   if iters>=6 and (history[-6]['best_J']-self.best['J'])/history[-6]['best_J']<.001:raise PracticalStop('Practical stagnation <0.1% objective improvement over five accepted steps; not strictKKT')
  try:
   res=minimize(fg,self.x0,jac=True,method='L-BFGS-B',bounds=[(v-math.pi,v+math.pi) for v in self.x0[:3]]+[(LO,HI)],callback=cb,options={'maxiter':20,'maxls':8,'ftol':1e-5,'gtol':1e-3})
   status={'reason':str(res.message),'optimizer_success':bool(res.success),'strict_KKT_certified':False}
  except PracticalStop as e:status={'reason':str(e),'strict_KKT_certified':False}
  assert self.best['J']<=initial['J']
  candidates=sorted(self.cache.values(),key=lambda r:r['mean_mT'],reverse=True);pareto=[];jbest=float('inf')
  for c in candidates:
   if c['J']<jbest:pareto.append(c);jbest=c['J']
  result={'utc':now(),'depth_mm':self.depth,'initial':initial,'selected':self.best,'termination':status,'iterations':iters,'gradient_evaluations':self.calls,'unique_FEM_evaluations':len(self.cache),'elapsed_s':time.monotonic()-start,'mean_ratio_final_initial':self.best['mean_mT']/initial['mean_mT'],'pareto_candidates':pareto,'note':'Unconstrained mean-field3D optimization; compare field strength and normalized/absolute residual. Local candidate, not global optimum.'}
  save(self.D/'results/selected_candidate.json',self.best);save(self.D/'results/optimization_result.json',result);print(json.dumps({'event':'optimization_complete','depth':self.depth,'weighted_RMS_ppm':self.best['weighted_RMS_ppm'],'mean_mT':self.best['mean_mT'],'termination':status}),flush=True)
 def close(self):self.pool.shutdown(wait=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('depth',type=int,choices=[60,80]);p.add_argument('phase',choices=['diagnose','optimize']);a=p.parse_args();s=Search(a.depth)
 try:getattr(s,a.phase)()
 finally:s.close()
