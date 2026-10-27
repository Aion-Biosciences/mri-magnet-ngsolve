"""Guarded sequential prerequisites, concurrent independent meshes/validations."""
import json,os,shutil,subprocess,time
from pathlib import Path
from worker_supervisor import dump,utc
B=Path(__file__).resolve().parent;D=json.loads((B/'deployment.json').read_text());OLD=Path(D['existing_environment'])
T=[]
def event(name,start,end,wall,**extra):
 T.append(dict(stage=name,start_UTC=start,end_UTC=end,elapsed_s=wall,**extra));dump(B/'timing_stages.json',T)
def run(name,mode,threads,case=None,cpustart=0,prepared=False,parallel=False,timeout=1800):
 cmd=[str(OLD/'env/bin/python'),'-B',str(B/'worker_supervisor.py'),'--name',name,'--mode',mode,'--threads',str(threads),'--cpus',','.join(map(str,range(cpustart,cpustart+threads))),'--timeout',str(timeout)]
 if case:cmd+=['--case',case]
 if prepared:cmd+=['--prepared']
 if parallel:cmd+=['--allow-independent-validation']
 with (B/'logs'/(name+'_supervisor.log')).open('xb') as f:p=subprocess.Popen(cmd,cwd=B,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
 return p
def waitall(jobs,stage):
 while any(p.poll() is None for n,p in jobs):
  dump(B/'optimization_controller_status.json',dict(UTC=utc(),stage=stage,controller_PID=os.getpid(),jobs=[dict(name=n,PID=p.pid,returncode=p.poll()) for n,p in jobs]));time.sleep(5)
 assert all(p.returncode==0 for n,p in jobs),[(n,p.returncode) for n,p in jobs]
def main():
 try:
  begin=utc();t=time.monotonic();jobs=[]
  for case,start in [('base',0),('refined',24),('expanded',8)]:
   name='mesh_'+case;shutil.copytree(B/'template',B/'runs'/name);jobs.append((name,run(name,'mesh',8,case,start,True,True,1200)));time.sleep(1)
  waitall(jobs,'three_meshes_running');event('meshing_three_parallel',begin,utc(),time.monotonic()-t,concurrency=3,threads_per_job=8)
  for case in ['base','refined','expanded']:
   folder={'base':'base','refined':'mesh_refined','expanded':'boundary_expanded'}[case];shutil.copytree(B/'runs'/('mesh_'+case)/'inputs/source_run/meshes'/folder,B/'template/inputs/source_run/meshes'/folder)
  begin=utc();t=time.monotonic();p=run('baseline','check-start',24,timeout=1800);waitall([('baseline',p)],'baseline_derivative_test');event('baseline_and_directional_derivatives',begin,utc(),time.monotonic()-t)
  base=B/'runs/baseline';assert json.loads((base/'results/gradient_validation.json').read_text())['passed']
  job=B/'runs/optimization';shutil.copytree(base,job)
  for n in ['logs','checkpoints','tmp']:shutil.move(str(job/n),str(job/(n+'_baseline_copy')));(job/n).mkdir()
  shutil.move(str(job/'results/evaluations.jsonl'),str(job/'reference/baseline_evaluations.jsonl'))
  total_start=utc();total_t=time.monotonic();p=run('optimization','optimize',24,prepared=True,timeout=25200);waitall([('optimization',p)],'optimization_running');event('optimization',total_start,utc(),time.monotonic()-total_t)
  r=json.loads((job/'results/optimizer_result.json').read_text());assert r['best_feasible']['mean_B_T']>=.040
  begin=utc();t=time.monotonic();jobs=[]
  for case,start in [('base',0),('refined',24),('expanded',8)]:
   name='validation_'+case;v=B/'runs'/name;shutil.copytree(job,v)
   for n in ['logs','checkpoints','tmp']:shutil.move(str(v/n),str(v/(n+'_optimization_copy')));(v/n).mkdir()
   shutil.move(str(v/'results/evaluations.jsonl'),str(v/'reference/optimization_evaluations.jsonl'))
   jobs.append((name,run(name,'validate',8,case,start,True,True,1200)));time.sleep(1)
  waitall(jobs,'three_independent_validations_running');event('independent_validations_three_parallel',begin,utc(),time.monotonic()-t,concurrency=3,threads_per_job=8)
  results={c:json.loads((B/'runs'/('validation_'+c)/'results'/('validation_'+c+'.json')).read_text()) for c in ['base','refined','expanded']}
  summary=dict(UTC=utc(),stage='validation_complete_review_pending',optimization_validation_start_UTC=total_start,optimization_validation_end_UTC=utc(),optimization_validation_criticalpath_s=time.monotonic()-total_t,mean_constraints_all_pass=all(r['mean_B_T']>=.040 for r in results.values()),results={c:{k:r[k] for k in ['mean_B_T','RMS_ppm','weighted_RMS_ppm','residual_RMS_ppm','slope_RMS_ppm','gx_T_per_m','gz_T_per_m','validation_wall_s']} for c,r in results.items()})
  dump(B/'COMPUTATION_SUMMARY.json',summary);dump(B/'optimization_controller_status.json',summary)
 except BaseException as ex:dump(B/'optimization_controller_status.json',dict(UTC=utc(),stage='failed',error=repr(ex)));raise
if __name__=='__main__':main()
