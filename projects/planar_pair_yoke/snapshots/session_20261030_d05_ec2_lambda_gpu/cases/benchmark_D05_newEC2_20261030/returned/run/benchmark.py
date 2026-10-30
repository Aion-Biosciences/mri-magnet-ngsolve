"""Explicit cold baseline then exactly three major callbacks. Never auto-launch."""
from pathlib import Path
import os,sys,json,time,datetime,subprocess,shutil,argparse,hashlib
for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
R=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'code'))
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def save(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix('.tmp');t.write_text(json.dumps(v,indent=2),encoding='utf8');os.replace(t,p)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
parser=argparse.ArgumentParser();parser.add_argument('action',choices=['configure','baseline','optimize','status']);parser.add_argument('--threads',type=int);parser.add_argument('--workers',type=int);parser.add_argument('--reserve-gib',type=float);parser.add_argument('--worker-limit-gib',type=float,default=48);args=parser.parse_args()
if args.action=='status':
 print(json.dumps({n:read(R/n) if (R/n).exists() else None for n in ['benchmark_status.json','status.json','heartbeat.json','baseline/fit_result.json','results/optimization_result.json']},indent=2));raise SystemExit
import psutil
s=read(R/'config/experiment.json')
if args.action=='configure':
 assert not (R/'baseline').exists() and not (R/'ACTIVE.json').exists()
 assert args.threads and args.workers and args.reserve_gib and args.threads*args.workers<=len(os.sched_getaffinity(0))
 assert psutil.virtual_memory().available/2**30>args.reserve_gib+args.workers*8,'Insufficient conservative RAM allowance; inspect actual solver RSS before batch'
 s.update(worker_threads=args.threads,maximum_concurrent_workers=args.workers,memory_reserve_gib=args.reserve_gib,memory_before_eval_gib=args.reserve_gib+8,max_worker_RSS_gib=args.worker_limit_gib,resource_plan_verified=True)
 save(R/'config/experiment.json',s);save(R/'resource_plan.json',dict(utc=now(),workers=args.workers,NGSolve_threads=args.threads,BLAS_threads=1,reserve_gib=args.reserve_gib,worker_RSS_limit_gib=args.worker_limit_gib,available_bytes=psutil.virtual_memory().available,logical_cpus=psutil.cpu_count(),affinity=sorted(os.sched_getaffinity(0)),physically_changed=False));raise SystemExit
assert s['resource_plan_verified'] and s['benchmark_major_iterations']==3 and s['resume_from_best'] is False
assert not (R/'ACTIVE.json').exists(),'Existing job must be inspected; do not launch duplicate'
for n in ['logs','evaluations','results','tmp','cache','validation']:(R/n).mkdir(exist_ok=True)
env=dict(os.environ);env.update(D05_MEMORY_RESERVE_GIB=str(s['memory_reserve_gib']),D05_FEM_MEMORY_LIMIT_GIB=str(s['max_worker_RSS_gib']),PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
if args.action=='baseline':
 assert not (R/'baseline').exists(),'Baseline is cold and one-time; preserve existing result'
 from design3d import build
 B=R/'baseline';cfg=build(read(R/'config/geometry_template.json'),s['initial_x_rad'],s['mean_floor_T'])
 for n in ['code','config','runs','tmp','cache','logs']:(B/n).mkdir(parents=True,exist_ok=True)
 for n in ['forward3d.py','geometry3d.py','material_inverse.py','roi_objective.py','evaluate_candidate.py']:shutil.copy2(R/'code'/n,B/'code'/n)
 shutil.copytree(R/'inputs_2d',B/'inputs_2d');save(B/'config/case3d.json',cfg);save(B/'request.json',dict(x_rad=s['initial_x_rad'],label='benchmark_cold_baseline',order=4,scale=1.3,extent=480.,threads=s['worker_threads']))
 env.update(TMPDIR=str(B/'tmp'),XDG_CACHE_HOME=str(B/'cache'));cmd=[sys.executable,'-u','-B',str(B/'code/evaluate_candidate.py')]
else:
 assert (R/'baseline/fit_result.json').exists() and not (R/'results/optimization_result.json').exists()
 assert not list((R/'evaluations').iterdir()),'Benchmark uses no previous FD cache'
 m=read(R/'baseline/fit_result.json');assert m['mean_feasible'] and m['nonlinear_residual']<1e-12
 s.update(initial_J=m['J'],initial_mean_mT=m['mean_mT']);save(R/'config/experiment.json',s)
 cmd=[sys.executable,'-u','-B',str(R/'code/run_optimize.py')]
start=time.perf_counter();peak=0;started=now();last_sample=0;last_status=0
with (R/'logs'/('benchmark_'+args.action+'.log')).open('x',encoding='utf8') as f:
 p=subprocess.Popen(cmd,cwd=R,env=env,stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
 save(R/'ACTIVE.json',dict(pid=p.pid,supervisor_pid=os.getpid(),action=args.action,utc=started,command=cmd))
 while p.poll() is None:
  if time.perf_counter()-last_sample>=1:
   rss=0;last_sample=time.perf_counter()
   try:
    parent=psutil.Process(p.pid)
    for proc in [parent]+parent.children(recursive=True):
     try:rss+=proc.memory_info().rss
     except psutil.Error:pass
   except psutil.Error:pass
   peak=max(peak,rss)
  if time.perf_counter()-last_status>=5:
   last_status=time.perf_counter();save(R/'benchmark_status.json',dict(utc=now(),action=args.action,pid=p.pid,elapsed_s=time.perf_counter()-start,process_tree_RSS_bytes=rss,peak_process_tree_RSS_bytes=peak,note='Supervisor liveness only; numerical progress is in status/heartbeat and worker Newton logs'))
  time.sleep(.2)
save(R/('benchmark_'+args.action+'_timing.json'),dict(start_utc=started,end_utc=now(),wall_s=time.perf_counter()-start,completion_poll_interval_s=.2,peak_process_tree_RSS_bytes=peak,peak_sample_interval_s=1,returncode=p.returncode,baseline_cache_for_optimizer=args.action=='optimize',FD_cache_at_start=0 if args.action=='optimize' else None,new_remeshed_cold_solves=True))
(R/'ACTIVE.json').unlink()
assert p.returncode==0,'Failed result is not accepted; inspect worker failure logs'
if args.action=='baseline':
 m=read(R/'baseline/fit_result.json');old=read(R.parent/'reference/m5_baseline_fit.json')
 save(R/'baseline_comparison.json',dict(new=m,old=old,mean_difference_mT=m['mean_mT']-old['mean_mT'],objective_difference_ppm=m['weighted_RMS_ppm']-old['weighted_RMS_ppm'],DOF_equal=m['DOF']==old['DOF'],same_accuracy=m['accuracy']==old['accuracy'],new_residual_pass=m['nonlinear_residual']<1e-12,need_manual_reproducibility_review_before_optimizer=True))
print(json.dumps(dict(action=args.action,complete=True,wall_s=time.perf_counter()-start)))
