from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import subprocess,json,os,sys
ROOT=Path(__file__).resolve().parent
def run(s):
 env=os.environ.copy();env.update(PYTHONUTF8='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
 r=subprocess.run([sys.executable,str(ROOT/'plot_case.py'),s['id']],capture_output=True,text=True,encoding='utf-8',timeout=180,env=env)
 if r.returncode:raise RuntimeError(s['id']+r.stderr[-2000:])
 return s['id']
if __name__=='__main__':
 with ThreadPoolExecutor(max_workers=2) as p:
  for f in as_completed([p.submit(run,s) for s in json.loads((ROOT/'cases.json').read_text(encoding='utf-8'))]):print('finished',f.result(),flush=True)
