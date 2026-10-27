"""Run fresh z60 baseline/gradient gates, then one bounded optimization."""
import json,os,shutil,subprocess,time
from pathlib import Path
from worker_supervisor import dump,utc
B=Path(__file__).resolve().parent;D=json.loads((B/'deployment.json').read_text());OLD=Path(D['existing_environment'])
def main():
 status=B/'optimization_controller_status.json';assert not status.exists()
 try:
  for name,mode,timeout in [('baseline','check-start',1800),('optimization','optimize',25200)]:
   if mode=='optimize':
    base=B/'runs/baseline';assert json.loads((base/'results/start_check_z60.json').read_text())['passed']
    job=B/'runs'/name;shutil.copytree(base,job)
    for n in ['logs','checkpoints','tmp']:
     shutil.move(str(job/n),str(job/(n+'_baseline_copy')));(job/n).mkdir()
    if (job/'results/evaluations.jsonl').exists():shutil.move(str(job/'results/evaluations.jsonl'),str(job/'reference/baseline_evaluations.jsonl'))
   cmd=[str(OLD/'env/bin/python'),'-B',str(B/'worker_supervisor.py'),'--name',name,'--mode',mode,'--threads','8','--timeout',str(timeout)]
   if mode=='optimize':cmd+=['--prepared']
   with (B/'logs'/(name+'_supervisor.log')).open('xb') as f:
    p=subprocess.Popen(cmd,cwd=B,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
    while p.poll() is None:
     dump(status,dict(UTC=utc(),stage=name+'_running',PID=os.getpid(),supervisor_PID=p.pid,threads=8))
     try:p.wait(timeout=10)
     except subprocess.TimeoutExpired:pass
   assert p.returncode==0,(name,'failed')
  r=json.loads((B/'runs/optimization/results/optimizer_result.json').read_text())
  dump(status,dict(UTC=utc(),stage='optimizer_returned_validation_pending',solver_success=r['solver_success'],stop_reason=r['stop_reason'],CV_ppm=r['best_feasible']['RMS_ppm'],mean_mT=r['best_feasible']['mean_B_T']*1000,projected_gradient=r['projected_polar_gradient_inf_scaled']))
 except BaseException as e:dump(status,dict(UTC=utc(),stage='failed',error=repr(e)));raise
if __name__=='__main__':main()
