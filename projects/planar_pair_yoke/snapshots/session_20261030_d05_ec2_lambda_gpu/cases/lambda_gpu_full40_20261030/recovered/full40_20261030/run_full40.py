"""Warm restart D05 GPU optimization, total <=40 iterations including benchmark 3."""
import datetime,hashlib,json,os,pathlib,shutil,subprocess,sys,threading,time,traceback
ROOT=pathlib.Path(__file__).resolve().parent
BASE=ROOT.parent;P=BASE/'project';old=P/'runs/lambda_gpu_3iter';run=P/'runs/lambda_gpu_full40_20261030'
start=time.monotonic();done=threading.Event();stage='prepare'
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def read(p):return json.loads(pathlib.Path(p).read_text())
def write(p,v):
 p=pathlib.Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(v,indent=2));t.replace(p)
def event(s,**kw):
 global stage
 stage=s;r=dict(utc=utc(),stage=s,elapsed_s=time.monotonic()-start,**kw);write(ROOT/'pipeline_status.json',r)
 with (ROOT/'pipeline_events.jsonl').open('a') as f:f.write(json.dumps(r)+'\n')
 print(json.dumps(r),flush=True)
def relocate(v):
 if isinstance(v,str):return v.replace(str(old),str(run))
 if isinstance(v,list):return [relocate(x) for x in v]
 if isinstance(v,dict):return {k:relocate(x) for k,x in v.items()}
 return v
def monitor():
 import psutil
 proc=psutil.Process();peak=0
 with (ROOT/'resource_samples.jsonl').open('x') as f:
  while not done.wait(5):
   children=[]
   for c in proc.children(recursive=True):
    try:children.append(dict(pid=c.pid,RSS=c.memory_info().rss,CPU_s=sum(c.cpu_times()[:2])))
    except psutil.Error:pass
   peak=max(peak,sum(v['RSS'] for v in children));q=subprocess.run(['nvidia-smi','--query-gpu=memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True)
   r=dict(utc=utc(),stage=stage,elapsed_s=time.monotonic()-start,children=children,peak_RSS_bytes=peak,available_bytes=psutil.virtual_memory().available,GPU_memory_MiB_util_percent=q.stdout.strip())
   f.write(json.dumps(r)+'\n');f.flush();write(ROOT/'pipeline_heartbeat.json',r)
def execute(label,script):
 event(label);t=time.monotonic();env=dict(os.environ);env.update(NGSOLVE_FAST_ENV=str(BASE/'env'),PYTHONDONTWRITEBYTECODE='1')
 with (ROOT/(label+'.log')).open('x') as log:
  child=subprocess.Popen(['bash',str(run/'linux_python.sh'),str(script)],cwd=run,env=env,stdout=log,stderr=subprocess.STDOUT)
  write(ROOT/'active_child.json',dict(stage=label,pid=child.pid,utc=utc()));rc=child.wait()
 event(label+'_finished',returncode=rc,seconds=time.monotonic()-t)
 if rc:raise RuntimeError(label+' failed')
try:
 event('prepare')
 previous=read(old/'results/optimization_result.json');assert previous['iterations']==3
 assert not run.exists(),'No overwrite or duplicate execution'
 run.mkdir()
 for d in ['code','config','inputs_2d','baseline','evaluations']:
  shutil.copytree(old/d,run/d,ignore=shutil.ignore_patterns('__pycache__','cache','tmp'))
 for n in ['linux_python.sh','requirements-gpu-linux.txt','prepared.json']:shutil.copy2(old/n,run/n)
 for d in ['results','output','logs','validation','tmp','cache']:(run/d).mkdir()
 for f in run.rglob('*.json'):
  obj=read(f);revised=relocate(obj)
  if obj!=revised:write(f,revised)
 archive=run/'phase_archive/benchmark3';(archive/'results').mkdir(parents=True)
 for f in (old/'results').glob('*.json'):shutil.copy2(f,archive/'results'/f.name)
 shutil.copytree(old/'config',archive/'config')
 for n in ['status.json','heartbeat.json','progress.jsonl']:
  if (old/n).exists():shutil.copy2(old/n,archive/n)
 spec=read(run/'config/experiment.json');spec.update(max_accepted_iterations=37,resume_from_best=True,continuation_phase=2,total_requested_iteration_cap=40,prior_iterations=3)
 write(run/'config/experiment.json',spec)
 write(run/'resume_record.json',dict(utc=utc(),source_run=str(old),source_selected_SHA256=hashlib.sha256((old/'results/selected_candidate.json').read_bytes()).hexdigest(),warm_start_angles=previous['selected']['angles10_rad'],source_mean_mT=previous['selected']['mean_mT'],source_weighted_RMS_ppm=previous['selected']['weighted_RMS_ppm'],previous_iterations=3,remaining_maximum_iterations=37,optimizer_state='Warm restart at best feasible angles; internal SLSQP Hessian is not serialized. Original bounds and objective scaling retained.',physical_and_solver_settings_unchanged=True))
 # The original validation driver imports the CPU Search implementation; the GPU
 # run_optimize.py is only a launcher and intentionally exports no Search symbol.
 path=run/'code/final_checks_adaptive.py';s=path.read_text();assert 'from run_optimize import Search,R,save,utc' in s
 path.write_text(s.replace('from run_optimize import Search,R,save,utc','from run_optimize_cpu import Search,R,save,utc'))
 shutil.copy2(ROOT/'prepare_final_gradient.py',run/'code/prepare_final_gradient.py')
 write(run/'validation/optimization_code_manifest.json',{f.relative_to(run).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in (run/'code').glob('*.py')})
 watch=threading.Thread(target=monitor,daemon=True);watch.start()
 execute('gpu_optimization',run/'code/run_optimize.py')
 result=read(run/'results/optimization_result.json');assert result['iterations']<=37
 write(ROOT/'optimization_summary.json',dict(utc=utc(),prior_iterations=3,new_iterations=result['iterations'],total_iterations=3+result['iterations'],selected=result['selected'],termination=result['termination']))
 event('optimization_complete',total_iterations=3+result['iterations'],mean_mT=result['selected']['mean_mT'],weighted_RMS_ppm=result['selected']['weighted_RMS_ppm'],termination=result['termination'])
 execute('selected_gradient_check',run/'code/prepare_final_gradient.py')
 # Optimization remains one GPU worker/8 CPU threads; independent CPU checks are
 # run only afterwards, up to three workers x8 threads within the 30-vCPU host.
 shutil.copy2(run/'config/experiment.json',run/'validation/optimization_config.json')
 spec=read(run/'config/experiment.json');spec['maximum_concurrent_workers']=3;write(run/'config/experiment.json',spec)
 write(run/'validation/verification_resources.json',dict(method='independent CPU cold/p5/outer',workers=3,NGSolve_threads_each=8,BLAS_threads=1,max_RSS_GiB_each=spec['max_worker_RSS_gib'],GPU_optimization_finished_before_start=True))
 execute('independent_CPU_checks',run/'code/final_checks_adaptive.py')
 execute('saved_field_export',run/'code/export_final.py')
 execute('deliverable_consistency',run/'code/validate_deliverables.py')
 v=read(run/'results/final_validation.json')
 event('numerical_complete',total_iterations=3+result['iterations'],verified_mean_mT=v['reference']['mean_mT'],verified_weighted_RMS_ppm=v['reference']['weighted_RMS_ppm'],all_constraints_passed=v['all_mean_constraints_passed'],remaining='Deer recovery, plotting and visual review')
except BaseException:
 write(ROOT/'pipeline_failure.json',dict(utc=utc(),traceback=traceback.format_exc()));event('failed');raise
finally:
 done.set()
 if 'watch' in globals():watch.join()
