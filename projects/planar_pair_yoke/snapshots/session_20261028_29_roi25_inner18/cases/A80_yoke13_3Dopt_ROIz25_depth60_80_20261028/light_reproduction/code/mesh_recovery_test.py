"""Two guarded cold checks of an air-only meshing partition change."""
from pathlib import Path
import os,sys,json,time,shutil,subprocess,datetime
import psutil
from resource_slots import worker_slot
R=Path(__file__).resolve().parents[1];depth=int(sys.argv[1]) if len(sys.argv)>1 else 80
assert depth in [60,80]
T=R/('validation/air_partition_recovery60' if depth==60 else 'validation/air_partition_recovery');T.mkdir(exist_ok=False)
def save(p,v):
 t=p.with_suffix('.tmp');t.write_text(json.dumps(v,indent=2));os.replace(t,p)
initial=json.loads((R/f'depth{depth}/results/initial.json').read_text())
if depth==80:sources=[('initial',Path(initial['source_folder'])),('difficult',R/'depth80/evaluations/eval_0010_4670b703c649d2c2')]
else:
 rows=[json.loads(p.read_text()) for p in (R/'depth60/evaluations').glob('*/fit_result.json')]
 best=min(rows,key=lambda r:r['J']);sources=[('initial',Path(initial['source_folder'])),('current_best',Path(best['source_folder']))]
records=[]
for label,source in sources:
 with worker_slot(R,5):
  D=T/label;D.mkdir()
  for n in ['config','runs','logs','tmp','cache']:(D/n).mkdir()
  shutil.copytree(R/'code',D/'code');shutil.copytree(R/'inputs_2d',D/'inputs_2d')
  c=json.loads((source/'config/case3d.json').read_text());c['air_partition_policy']='avoid_magnet_cuts_v1';save(D/'config/case3d.json',c)
  q=json.loads((source/'request.json').read_text());save(D/'request.json',q)
  env=dict(os.environ);env.update(TMPDIR=str(D/'tmp'),XDG_CACHE_HOME=str(D/'cache'))
  start=time.monotonic()
  with (D/'logs/worker.log').open('x') as f:
   p=subprocess.Popen([sys.executable,'-u','-B',str(D/'code/evaluate_candidate.py')],cwd=D,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT)
   while p.poll() is None:
    save(T/'status.json',dict(stage=label,pid=p.pid,elapsed_s=time.monotonic()-start,utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
    if time.monotonic()-start>1200 or psutil.Process(p.pid).memory_info().rss>32*2**30:
     p.terminate();p.wait(timeout=30);raise RuntimeError('recovery test guard')
    time.sleep(3)
  assert p.returncode==0,label
  v=json.loads((D/'fit_result.json').read_text());v['test_wall_s']=time.monotonic()-start;v['label']=label;records.append(v);save(T/'results.json',records)
save(T/'status.json',dict(stage='complete',utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
