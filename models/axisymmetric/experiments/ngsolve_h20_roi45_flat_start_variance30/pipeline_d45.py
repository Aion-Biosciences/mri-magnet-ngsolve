"""Join disjoint precomputations, then validate and render; no automatic visual QA or upload."""
from pathlib import Path
from datetime import datetime,timezone
import json,subprocess,sys,time
ROOT=Path(__file__).resolve().parent

def run(script,log):
 print('RUN',script,flush=True)
 with (ROOT/'logs'/log).open('w',encoding='utf-8') as f:subprocess.run([sys.executable,script],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,check=True)

def main():
 start=time.perf_counter()
 required=['optimization_summary.json','initial_forward_precompute_complete.json','known_order_precompute_complete.json']
 while not all((ROOT/'study'/n).exists() for n in required):
  for n in ['optimization.log','known_shape_precompute.log','known_order_precompute.log']:
   p=ROOT/'logs'/n
   if p.exists() and 'Traceback (most recent call last)' in p.read_text(encoding='utf-8',errors='replace'):
    raise RuntimeError('Upstream process failed; preserve files and inspect '+n)
  time.sleep(10)
 print('UPSTREAM COMPLETE',time.perf_counter()-start,flush=True)
 from optimization_run import write_json
 write_json(ROOT/'study/pipeline_join.json',{'utc':datetime.now(timezone.utc).isoformat(),'wait_s_overlapping_upstream_work':time.perf_counter()-start,'all_upstream_complete':True})
 workers=[]
 for script,log in [('precompute_optimized_common_d45.py','optimized_common_precompute.log'),('precompute_final_gradient_d45.py','final_gradient_precompute.log')]:
  f=(ROOT/'logs'/log).open('w',encoding='utf-8');workers.append((subprocess.Popen([sys.executable,script],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT),f))
 try:
  run('validate_d45.py','validation.log')
 finally:
  for proc,f in workers:proc.wait();f.close()
 for proc,_ in workers:assert proc.returncode==0
 run('finalize_d45.py','final_checks.log');run('report_d45.py','report.log')
 print('REPORT READY FOR ACTUAL PIXEL INSPECTION',flush=True)
if __name__=='__main__':main()
