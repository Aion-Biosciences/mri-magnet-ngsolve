import datetime,hashlib,shutil,subprocess,time,math,psutil
assert json.loads((B/'job_states/optimization.json').read_text())['stage']=='complete'
for c in ['base','refined','expanded']:assert json.loads((B/'job_states'/('validation_'+c+'.json')).read_text())['stage']=='complete'
v=json.loads((B/'runs/validation_base/results/validation_base.json').read_text())
ex=json.loads((B/'runs/validation_expanded/results/validation_expanded.json').read_text())
sel=json.loads((B/'runs/optimization/results/selected_candidate.json').read_text())
q=sel['parameters'];g=v['objective_stationarity_diagnostic']['sensitivity_timing']['mean_source_gradient']
angle_grad=[-q[i+16]*g[i]+q[i]*g[i+16] for i in range(16)]
target=max(.040100,.040+v['mean_B_T']-min(json.loads((B/'runs'/('validation_'+c)/'results'/('validation_'+c+'.json')).read_text())['mean_B_T'] for c in ['base','refined','expanded'])+.000025);delta=target-v['mean_B_T'];den=sum(x*x for x in angle_grad)
da=[delta*x/den for x in angle_grad];assert max(abs(x) for x in da)<.02
strength=[min(3.,math.hypot(q[i],q[i+16])) for i in range(16)]
angle=[math.atan2(q[i+16],q[i])+da[i] for i in range(16)]
qn=[s*math.cos(a) for s,a in zip(strength,angle)]+[s*math.sin(a) for s,a in zip(strength,angle)]
assert all(math.hypot(qn[i],qn[i+16])<=3+1e-12 for i in range(16))
record=dict(UTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),method='Single angle-only minimum-norm linearized mean-field feasibility restoration; no optimizer restart',reason='Expanded-boundary independent mean below requested physical0.040T',original_CV_ppm=v['RMS_ppm'],original_base_mean_T=v['mean_B_T'],original_expanded_mean_T=ex['mean_B_T'],physical_bound_T=.040,base_prediction_target_T=target,linearized_mean_increment_T=delta,predicted_expanded_mean_T=ex['mean_B_T']+delta,max_angle_change_degrees=max(abs(x) for x in da)*180/math.pi,strengths_unchanged=True,angle_changes_rad=da,original_parameters=q,restored_parameters=qn,original_candidate_sha256=hashlib.sha256((B/'runs/optimization/results/selected_candidate.json').read_bytes()).hexdigest(),interpretation='The numerical margin is a documented restoration target, not a changed physical mean bound or additional optimization.')
sel.update(parameters=qn,selection='Practical-plateau solution plus documented one-step mean-field feasibility restoration; validate on all three domains',restoration=record)
assert not (B/'FEASIBILITY_RESTORATION.json').exists()
(B/'FEASIBILITY_RESTORATION.json').write_text(json.dumps(record,indent=2)+'\n')
assert psutil.virtual_memory().available>160*2**30
launched=[]
for c,start in [('base',0),('refined',24),('expanded',8)]:
 name='validation_restored_'+c;job=B/'runs'/name;shutil.copytree(B/'runs'/('validation_'+c),job)
 for sub in ['logs','checkpoints','tmp']:
  shutil.move(str(job/sub),str(job/(sub+'_prerestoration_copy')));(job/sub).mkdir()
 shutil.move(str(job/'results'/('validation_'+c+'.json')),str(job/'reference'/('prerestoration_validation_'+c+'.json')))
 (job/'results/selected_candidate.json').write_text(json.dumps(sel,indent=2)+'\n')
 cpus=','.join(map(str,range(start,start+8)))
 with (B/'logs'/(name+'_supervisor.log')).open('xb') as f:
  p=subprocess.Popen([str(OLD/'env/bin/python'),'-B',str(B/'worker_supervisor.py'),'--name',name,'--mode','validate','--case',c,'--threads','8','--cpus',cpus,'--timeout','2400','--prepared','--allow-independent-validation'],cwd=B,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
 launched.append(dict(case=c,supervisor_PID=p.pid,CPUs=cpus,directory=str(job)));time.sleep(1)
launch=dict(UTC=datetime.datetime.now(datetime.timezone.utc).isoformat(),threads_per_worker=8,BLAS_threads=1,jobs=launched,same_selected_candidate_sha256=hashlib.sha256((job/'results/selected_candidate.json').read_bytes()).hexdigest())
(B/'restored_validation_launch.json').write_text(json.dumps(launch,indent=2)+'\n');print(json.dumps({'restoration':record,'launch':launch},indent=2))
