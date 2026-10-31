"""One fresh ROI35 baseline, then the inherited constrained optimization."""
from pathlib import Path
import os,json,sys,shutil,subprocess,datetime,traceback
import numpy as np
from design3d import build
R=Path(__file__).resolve().parents[1]
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def save(p,d):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);q=p.with_suffix('.tmp');q.write_text(json.dumps(d,indent=2));os.replace(q,p)
def stage(name,**kw):
 d=dict(utc=now(),pid=os.getpid(),stage=name,**kw);save(R/'pipeline_status.json',d);print(json.dumps(d),flush=True)
try:
 for n in ['evaluations','results','output','baseline','logs','tmp','cache','validation']:(R/n).mkdir(exist_ok=True)
 assert not (R/'baseline/fit_result.json').exists() and not (R/'launch.json').exists()
 s=json.loads((R/'config/experiment.json').read_text());t=json.loads((R/'config/geometry_template.json').read_text());x=np.array(s['initial_x_rad']);c=build(t,x,.028)
 B=R/'baseline'
 for n in ['code','config','runs','tmp','cache','logs']:(B/n).mkdir()
 for n in ['evaluate_candidate.py','forward3d.py','geometry3d.py','material_inverse.py','roi_objective.py']:shutil.copy2(R/'code'/n,B/'code'/n)
 shutil.copytree(R/'inputs_2d',B/'inputs_2d');save(B/'config/case3d.json',c);save(B/'case3d.json',c)
 save(B/'request.json',dict(x_rad=x.tolist(),order=4,scale=1.3,extent=480.,threads=16,label='fresh_ROI35_baseline'))
 env=dict(os.environ);env.update(TMPDIR=str(B/'tmp'),XDG_CACHE_HOME=str(B/'cache'))
 stage('initial_ROI35_cold_solve',mean_floor_mT=28.,initial_outer_angle_deg=c['outer_angle_deg'])
 with (R/'logs/baseline.log').open('x') as f:subprocess.run([sys.executable,'-u','-B',str(B/'code/evaluate_candidate.py')],cwd=B,env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
 m=json.loads((B/'fit_result.json').read_text());assert m['mean_feasible'] and m['nonlinear_residual']<1e-12
 s.update(initial_J=m['J'],initial_mean_mT=m['mean_mT']);save(R/'config/experiment.json',s)
 shutil.copy2(B/'runs/state/axis.csv',B/'axis.csv')
 stage('initial_ROI35_complete',mean_mT=m['mean_mT'],weighted_RMS_ppm=m['weighted_RMS_ppm'],center_mT=m['center_mT'])
 with (R/'logs/optimizer.log').open('x') as f:
  p=subprocess.Popen([sys.executable,'-u','-B',str(R/'code/run_optimize.py')],cwd=R,stdout=f,stderr=subprocess.STDOUT)
  save(R/'launch.json',dict(utc=now(),pid=p.pid,command=[sys.executable,str(R/'code/run_optimize.py')],max_concurrent_FEM=6,threads_per_FEM=16,BLAS_threads=1,mean_floor_mT=28.,ROI_z_mm=35.))
  stage('optimization_running',optimizer_pid=p.pid);rc=p.wait()
  if rc:raise RuntimeError('Optimizer failed; saved checkpoint must be inspected')
 stage('optimization_complete_ready_for_validation',result=json.loads((R/'results/optimization_result.json').read_text())['termination'])
except BaseException as e:
 stage('failed',error=repr(e),traceback=traceback.format_exc());raise
