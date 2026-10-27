import os,json,shutil,subprocess,datetime
from pathlib import Path
B=Path(__file__).resolve().parent;D=json.loads((B/'deployment.json').read_text());OLD=Path(D['existing_environment'])
def status(d):
 d['UTC']=datetime.datetime.now(datetime.timezone.utc).isoformat();p=B/'controller_status.pending';p.write_text(json.dumps(d,indent=2)+'\n');os.replace(p,B/'controller_status.json')
def job(name,mode,timeout,prepared=False):
 cmd=[str(OLD/'env/bin/python'),'-B',str(B/'worker_supervisor.py'),'--name',name,'--mode',mode,'--threads','8','--timeout',str(timeout)]
 if prepared:cmd+=['--prepared']
 with (B/'logs'/(name+'_supervisor.log')).open('xb') as f:subprocess.run(cmd,cwd=B,stdout=f,stderr=subprocess.STDOUT,check=True)
 assert json.loads((B/'job_states'/(name+'.json')).read_text())['stage']=='complete'
try:
 status({'stage':'cold_baseline_and_objective_mean_gradient_validation'});job('baseline','check-start',1500)
 src=B/'runs/baseline';assert json.loads((src/'results/gradient_validation.json').read_text())['passed'];assert json.loads((src/'results/initial_metrics.json').read_text())['mean_field_feasible']
 dst=B/'runs/optimization';shutil.copytree(src,dst)
 for n in ['logs','checkpoints','tmp']:shutil.move(str(dst/n),str(dst/(n+'_baseline_copy')));(dst/n).mkdir()
 shutil.move(str(dst/'results/evaluations.jsonl'),str(dst/'reference/baseline_evaluations.jsonl'))
 status({'stage':'constrained_optimization'});job('optimization','optimize',25200,True)
 r=json.loads((dst/'results/optimizer_result.json').read_text());status({'stage':'optimizer_terminal','solver_success':r['solver_success'],'reason':r['stop_reason'],'KKT':r['KKT'],'iterations':r['callback_iterations']})
except Exception as ex:status({'stage':'failed','error':repr(ex)});raise
