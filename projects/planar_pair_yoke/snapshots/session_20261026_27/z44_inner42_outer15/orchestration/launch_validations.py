import datetime,hashlib,shutil,subprocess,time,psutil
opt=B/'runs/optimization';r=json.loads((opt/'results/optimizer_result.json').read_text())
assert json.loads((B/'job_states/optimization.json').read_text())['stage']=='complete'
assert r['solver_success'] and r['projected_polar_gradient_inf_scaled']<=r['gtol_scaled']
assert r['best_feasible']['strength_constraints_passed'] and r['best_feasible']['state_solve']['final_relative_residual']<2e-14
own={os.getpid()}|{p.pid for p in psutil.Process().parents()};sample=[]
for p in psutil.process_iter():
 try:
  if p.pid not in own and p.status()!=psutil.STATUS_ZOMBIE:p.cpu_percent();sample.append(p)
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
time.sleep(2);busy=[]
for p in sample:
 try:
  if p.cpu_percent()>5 or p.memory_info().rss>256*2**20:busy.append({'PID':p.pid,'program':p.name()})
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
assert not busy and psutil.virtual_memory().available>(3*32+64)*2**30
T=json.loads((B/'benchmark_status.json').read_text())['selected_threads'];assert T<=8
starts={'base':0,'refined':24,'expanded':8};prepared=[]
for case,start in starts.items():
 name='validation_'+case;job=B/'runs'/name;shutil.copytree(opt,job)
 for n in ['logs','checkpoints','tmp']:
  shutil.move(str(job/n),str(job/(n+'_optimization_copy')));(job/n).mkdir()
 # Original optimizer output is preserved in this independent validation copy.
 (job/'RUNNING.lock').unlink(missing_ok=True)
 cpus=','.join(map(str,range(start,start+T)))
 assert not (B/'job_states'/(name+'.json')).exists()
 prepared.append((case,name,job,cpus))
launched=[]
for case,name,job,cpus in prepared:
 with (B/'logs'/(name+'_supervisor.log')).open('xb') as f:
  p=subprocess.Popen([str(OLD/'env/bin/python'),'-B',str(B/'worker_supervisor.py'),'--name',name,'--mode','validate','--case',case,'--threads',str(T),'--cpus',cpus,'--timeout','2400','--prepared','--allow-independent-validation'],cwd=B,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
 launched.append({'case':case,'supervisor_PID':p.pid,'CPUs':cpus,'directory':str(job)})
 time.sleep(1)
record={'UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'mode':'independent zero-initialized validation','threads_per_worker':T,'BLAS_threads':1,'disjoint_physical_CPUs':True,'same_selected_candidate_sha256':hashlib.sha256((opt/'results/selected_candidate.json').read_bytes()).hexdigest(),'jobs':launched}
(B/'validation_launch.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record,indent=2))
