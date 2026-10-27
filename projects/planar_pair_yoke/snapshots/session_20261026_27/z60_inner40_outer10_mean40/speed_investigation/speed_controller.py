import json,os,shutil,subprocess,time
from pathlib import Path
from speed_supervisor import dump,utc
import numpy as np
B=Path(__file__).resolve().parent;D=json.loads((B/'deployment.json').read_text());OLD=Path(D['existing_environment'])
def load(p):return json.loads(p.read_text())
def main():
 status=B/'speed_status.json';assert not status.exists();started=time.perf_counter();results=[]
 try:
  for T in [8,24]:
   name='replay_t'+str(T);job=B/'runs'/name;shutil.copytree(B/'speed_template',job)
   with (B/'logs'/(name+'_supervisor.log')).open('xb') as f:
    cmd=[str(OLD/'env/bin/python'),'-B',str(B/'speed_supervisor.py'),'--name',name,'--mode','replay','--threads',str(T),'--timeout','600','--prepared']
    p=subprocess.Popen(cmd,cwd=B,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
    while p.poll() is None:
     dump(status,dict(UTC=utc(),stage='running',current_threads=T,supervisor_PID=p.pid,completed=[{k:v for k,v in r.items() if k!='records'} for r in results]))
     try:p.wait(timeout=10)
     except subprocess.TimeoutExpired:pass
   assert p.returncode==0,(name,'failed');r=load(job/'results/replay.json');state=load(B/'job_states'/(name+'.json'));r.update(external_s=state['external_s'],peak_RSS_GiB=state['peak_RSS_GiB'])
   if results:
    checks=[]
    for a,b in zip(results[0]['records'],r['records']):
     ga=np.array(a['gradient']);gb=np.array(b['gradient']);rel=float(np.max(abs(ga-gb))/max(np.max(abs(ga)),1e-15));diff=abs(a['record']['RMS_ppm']-b['record']['RMS_ppm']);ma=np.asarray(a['record']['sensitivity']['mean_source_gradient']);mb=np.asarray(b['record']['sensitivity']['mean_source_gradient']);mrel=float(np.max(abs(ma-mb))/max(np.max(abs(ma)),1e-15));checks.append(dict(mean_gradient_relative_inf_difference=mrel,gradient_relative_inf_difference=rel,CV_difference_ppm=diff,Newton_updates_equal=a['record']['state_solve']['Newton_updates']==b['record']['state_solve']['Newton_updates']))
    assert all(x['gradient_relative_inf_difference']<1e-8 and x['mean_gradient_relative_inf_difference']<1e-8 and x['CV_difference_ppm']<1e-5 and x['Newton_updates_equal'] for x in checks)
    r['numerical_checks']=checks
   else:r['numerical_checks']='baseline'
   r['speedup_vs_8']=results[0]['total_s']/r['total_s'] if results else 1.;results.append(r)
  out=dict(UTC=utc(),stage='complete',total_elapsed_s=time.perf_counter()-started,selected_threads=min(results,key=lambda r:r['total_s'])['threads'],results=results,scope='Controlled three-state replay; single sample per setting, not a full optimizer rerun',production_optimizer_unchanged=True)
  dump(B/'speed_results.json',out);dump(status,{k:v for k,v in out.items() if k!='results'})
 except BaseException as exc:dump(status,dict(UTC=utc(),stage='failed',error=repr(exc)));raise
if __name__=='__main__':main()
