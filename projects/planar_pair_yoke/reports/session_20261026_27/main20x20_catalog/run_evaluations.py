from pathlib import Path
import subprocess,json,os,sys
from concurrent.futures import ThreadPoolExecutor,as_completed
ROOT=Path(__file__).resolve().parent
cases=json.loads((ROOT/'cases.json').read_text(encoding='utf-8'))
def work(s):
 env=os.environ.copy();env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
 r=subprocess.run([sys.executable,str(ROOT/'evaluate_saved.py'),s['id']],capture_output=True,text=True,encoding='utf-8',timeout=180,env=env)
 (ROOT/'data'/s['id']/'evaluation.log').write_text(r.stdout+'\n'+r.stderr,encoding='utf-8')
 if r.returncode:raise RuntimeError(s['id']+' '+r.stderr[-2000:])
 return s['id']
with ThreadPoolExecutor(max_workers=2) as pool:
 for f in as_completed([pool.submit(work,s) for s in cases]):print('finished',f.result(),flush=True)
