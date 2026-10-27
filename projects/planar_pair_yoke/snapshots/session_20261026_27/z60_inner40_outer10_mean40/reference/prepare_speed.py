import ast,hashlib,shutil,subprocess,time,psutil,datetime
for n in ['optimization','validation_restored_base','validation_restored_refined','validation_restored_expanded']:assert json.loads((B/'job_states'/(n+'.json')).read_text())['stage']=='complete'
assert (B/'report_inner40_outer10_z60_mean40_ja.pdf').is_file()
assert psutil.virtual_memory().available>128*2**30
for p in psutil.process_iter():
 try:
  cmd=p.cmdline()
  assert not (cmd and cmd[0]==str(OLD/'env/bin/python') and any(x.endswith('/run_ec2.py') for x in cmd) and p.status()!=psutil.STATUS_ZOMBIE),('existing numerical job',p.pid)
 except (psutil.NoSuchProcess,psutil.AccessDenied):pass
T=B/'speed_template'
if T.exists():
 assert not (B/'speed_status.json').exists() and not (B/'SPEED_PLAN.json').exists()
 for name in ['engine42.py','homogeneity_engine.py']:assert (T/'code'/name).read_bytes()==(B/'template/code'/name).read_bytes()
else:shutil.copytree(B/'template',T)
(T/'results').mkdir(exist_ok=True)
shutil.copy2(B/'replay_benchmark.py',T/'run_ec2.py')
records=[json.loads(x) for x in (B/'runs/optimization/results/evaluations.jsonl').read_text().splitlines()]
records.append(json.loads((B/'runs/validation_restored_base/results/validation_base.json').read_text()))
(T/'reference/optimizer_evaluations.jsonl').write_text('\n'.join(json.dumps(x) for x in records)+'\n')
shutil.copy2(B/'runs/optimization/results/initial_savedmesh.sol',T/'results/initial_savedmesh.sol')
p=T/'code/engine42.py';s=p.read_text();before=hashlib.sha256(p.read_bytes()).hexdigest()
def change(s,old,new):
 assert s.count(old)==1,old
 return s.replace(old,new)
s=change(s,"self.state_solve_calls+=1;theta=self.set_angles(theta);started=time.perf_counter()","self.state_solve_calls+=1;theta=self.set_angles(theta);started=time.perf_counter();timers=dict(residual_assembly_norm_s=0.,Jacobian_assembly_s=0.,factorization_s=0.,linear_solve_s=0.,line_search_s=0.)")
s=change(s,"self.form.Apply(self.zero,self.res);scale=", "tick=time.perf_counter();self.form.Apply(self.zero,self.res);scale=")
s=change(s,"history=[]\n        for iteration", "timers['residual_assembly_norm_s']+=time.perf_counter()-tick\n        history=[]\n        for iteration")
s=change(s,"            self.form.Apply(self.g.vec,self.res)","            tick=time.perf_counter();self.form.Apply(self.g.vec,self.res)")
s=change(s,"            history.append(dict(iteration=iteration", "            timers['residual_assembly_norm_s']+=time.perf_counter()-tick\n            history.append(dict(iteration=iteration")
s=change(s,"            self.form.AssembleLinearization(self.g.vec)","            tick=time.perf_counter();self.form.AssembleLinearization(self.g.vec);timers['Jacobian_assembly_s']+=time.perf_counter()-tick")
s=change(s,"            inverse=self.form.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky')", "            tick=time.perf_counter();inverse=self.form.mat.Inverse(self.fes.FreeDofs(),inverse='sparsecholesky');timers['factorization_s']+=time.perf_counter()-tick")
s=change(s,"            self.delta.data=inverse*self.res", "            tick=time.perf_counter();self.delta.data=inverse*self.res;timers['linear_solve_s']+=time.perf_counter()-tick")
s=change(s,"            old=self.g.vec.FV().NumPy().copy();alpha=1.","            tick=time.perf_counter();old=self.g.vec.FV().NumPy().copy();alpha=1.")
s=change(s,"            history[-1]['step']=alpha;self.newton_updates+=1", "            timers['line_search_s']+=time.perf_counter()-tick\n            history[-1]['step']=alpha;self.newton_updates+=1")
assert s.count('return dict(wall_s=time.perf_counter()-started,start_from=origin,history=history,')==2
s=s.replace('return dict(wall_s=time.perf_counter()-started,start_from=origin,history=history,','return dict(wall_s=time.perf_counter()-started,start_from=origin,history=history,phase_timers=timers,')
ast.parse(s);p.write_text(s)
p=T/'code/homogeneity_engine.py';s=p.read_text();s=change(s,"gradient=[];mean_gradient=[];defects=[];timings=[]","gradient=[];mean_gradient=[];defects=[];timings=[];solve_times=[];ROI_times=[]")
s=change(s,"            delta=self.locations.evaluate_prepared(db,self.prepared,self.mesh,self.revision)","            solve_times.append(time.perf_counter()-t);roi_tick=time.perf_counter()\n            delta=self.locations.evaluate_prepared(db,self.prepared,self.mesh,self.revision)")
s=change(s,"            gradient.append(dJ);mean_gradient.append(float(np.sum(self.w*np.sum(unit*delta,axis=-1))));defects.append(error);timings.append(time.perf_counter()-t)","            ROI_times.append(time.perf_counter()-roi_tick)\n            gradient.append(dJ);mean_gradient.append(float(np.sum(self.w*np.sum(unit*delta,axis=-1))));defects.append(error);timings.append(time.perf_counter()-t)")
s=change(s,"tangent_rhs_solve_ROI_s=timings,max_relative_linear_defect", "tangent_rhs_solve_ROI_s=timings,tangent_solve_defect_s=solve_times,ROI_derivative_s=ROI_times,max_relative_linear_defect")
ast.parse(s);p.write_text(s)
plan=dict(UTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),main_report_sha256=hashlib.sha256((B/'report_inner40_outer10_z60_mean40_ja.pdf').read_bytes()).hexdigest(),main_phase_complete=True,settings=[8,24],adaptive='Two settings only; measured earlier24thread benefit is retested on this40variable constrained model',states='Initial, middle optimizer, restored final from same all-right solved initial field',timing_only_instrumentation=True,kernel_before_sha256=before,kernel_instrumented_sha256=hashlib.sha256((T/'code/engine42.py').read_bytes()).hexdigest(),no_optimizer_rerun=True)
(B/'SPEED_PLAN.json').write_text(json.dumps(plan,indent=2)+'\n')
env=dict(os.environ);env.update(PATH=str(OLD/'env/bin')+':/usr/bin:/bin',LD_LIBRARY_PATH=str(OLD/'env/lib'),TMPDIR=str(B/'tmp'),XDG_CACHE_HOME=str(B/'cache'),PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
with (B/'logs/speed_controller.log').open('xb') as f:p=subprocess.Popen([str(OLD/'env/bin/python'),'-B',str(B/'speed_controller.py')],cwd=B,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
plan['controller_PID']=p.pid;print(json.dumps(plan,indent=2))
