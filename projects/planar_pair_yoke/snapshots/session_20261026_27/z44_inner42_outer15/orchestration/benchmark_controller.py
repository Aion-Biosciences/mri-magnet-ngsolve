"""Limited same-state 2D thread sweep, guarded by complete-vector agreement."""
import json,os,subprocess,time
from pathlib import Path
import numpy as np
from worker_supervisor import dump,utc
B=Path(__file__).resolve().parent;D=json.loads((B/'deployment.json').read_text());OLD=Path(D['existing_environment'])
def load(p):return json.loads(p.read_text())
def result(name):
 p=B/'runs'/name/'results';files=list(p.glob('start_check_*.json'));assert len(files)==1
 return load(files[0])
def main():
 state=B/'benchmark_status.json';assert not state.exists()
 started=time.monotonic();rows=[];ref=None
 try:
  while True:
   p=B/'job_states/check_t1.json';s=load(p) if p.exists() else {}
   if s.get('stage')=='failed':raise RuntimeError('First start check failed')
   if s.get('stage')=='complete':break
   if time.monotonic()-started>1900:raise RuntimeError('First check watchdog')
   dump(state,{'UTC':utc(),'stage':'waiting_for_check_t1'});time.sleep(5)
  for T in [1,2,4,8]:
   name='check_t'+str(T)
   if T>1:
    if T==8 and rows[2]['setup_forward_gradient_s']>=.95*rows[1]['setup_forward_gradient_s'] and rows[1]['setup_forward_gradient_s']>=.95*rows[0]['setup_forward_gradient_s']:
     dump(B/'benchmark_plateau.json',{'T8_skipped':True,'reason':'Neither T2 nor T4 improved more than 5 percent at its previous step'});break
    dump(state,{'UTC':utc(),'stage':'running','threads':T,'completed':rows})
    with (B/'logs'/('check_t'+str(T)+'_supervisor.log')).open('xb') as f:
     p=subprocess.run([str(OLD/'env/bin/python'),'-B',str(B/'worker_supervisor.py'),'--name',name,'--mode','check-start','--threads',str(T),'--timeout','1800'],cwd=B,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,timeout=1900)
    assert p.returncode==0
   s=load(B/'job_states'/(name+'.json'));assert s['stage']=='complete'
   r=result(name);assert r['passed'] and r['ndof']==676060 and r['relative_residual']<2e-14
   assert abs(r['RMS_difference_ppm'])<1e-5 and abs(r['mean_difference_mT'])<1e-8
   assert abs(r['projected_polar_gradient_inf_scaled']-9.767356791329137e-5)<1e-9
   g=np.asarray(r['source_gradient']);assert g.shape==(42,) and np.isfinite(g).all()
   if ref is None:ref=r
   differences={'RMS_ppm':abs(r['RMS_ppm']-ref['RMS_ppm']),'mean_mT':abs(r['mean_mT']-ref['mean_mT']),
    'gradient_max_abs':float(np.max(np.abs(g-ref['source_gradient'])))}
   limit=1e-12+1e-8*float(np.max(np.abs(ref['source_gradient'])))
   assert differences['RMS_ppm']<1e-5 and differences['mean_mT']<1e-8 and differences['gradient_max_abs']<=limit
   row={'threads':T,'external_s':s['external_s'],'setup_forward_gradient_s':r['elapsed_setup_forward_gradient_s'],
    'speedup_vs_T1':ref['elapsed_setup_forward_gradient_s']/r['elapsed_setup_forward_gradient_s'],'peak_RSS_GiB':s['peak_RSS_GiB'],
    'RMS_ppm':r['RMS_ppm'],'mean_mT':r['mean_mT'],'projected_polar_gradient_inf_scaled':r['projected_polar_gradient_inf_scaled'],
    'numerical_equivalence_passed':True,'differences_vs_T1':differences,'full_gradient_absolute_limit':limit,
    'forward':r['evaluation_record']['state_solve'],'sensitivity':r['evaluation_record']['sensitivity']}
   rows.append(row);dump(B/'benchmark_results.json',rows)
  fastest=min(r['setup_forward_gradient_s'] for r in rows)
  selected=min(r['threads'] for r in rows if r['setup_forward_gradient_s']<=1.05*fastest)
  dump(state,{'UTC':utc(),'stage':'complete','selected_threads':selected,'selection':'Fewest threads within 5% of fastest observed same-state setup+forward+42-tangent time','results':rows,'optimizer_started':False})
 except BaseException as e:dump(state,{'UTC':utc(),'stage':'failed','error':repr(e),'results':rows});raise
if __name__=='__main__':main()
