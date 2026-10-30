import csv,datetime,difflib,hashlib,json,pathlib
W=pathlib.Path(__file__).resolve().parent;R=W/'recovered';P=R/'project';run=P/'runs/lambda_gpu_3iter'
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
rows=lambda p:[json.loads(x) for x in p.read_text().splitlines() if x.strip()]
parse=lambda s:datetime.datetime.fromisoformat(s.replace('Z','+00:00'))
ev=rows(R/'pipeline_events.jsonl');accept=read(R/'CPU_GPU_acceptance.json');result=read(run/'results/optimization_result.json');rtx=read(W/'RTX5090_reference.json')
assert ev[-1]['stage']=='complete' and result['iterations']<=3 and accept['complete']
timings=[]
setup=rows(R/'setup_events.jsonl')
for a,b in zip(setup,setup[1:]):timings.append(dict(phase='setup:'+a['stage'],start_utc=a['utc'],end_utc=b['utc'],seconds=(parse(b['utc'])-parse(a['utc'])).total_seconds(),measurement='UTC event boundaries'))
for end in ev:
    if end['stage'].endswith('_finished'):
        name=end['stage'][:-9];begin=next(v for v in ev if v['stage']==name)
        timings.append(dict(phase=name,start_utc=begin['utc'],end_utc=end['utc'],seconds=end['seconds'],measurement='Native Linux monotonic; UTC cross-check'))
with (W/'timing.csv').open('w',newline='') as f:
    wr=csv.DictWriter(f,fieldnames=['phase','start_utc','end_utc','seconds','measurement']);wr.writeheader();wr.writerows(timings)
res=rows(R/'resource_samples.jsonl');peakgpu=max(int(v['GPU_memory_MiB_util_percent'].split(',')[0].strip()) for v in res if v['GPU_memory_MiB_util_percent'])
peakrss=max(v['peak_RSS_bytes'] for v in res)
history=read(run/'results/history.json');progress=rows(run/'progress.jsonl');start=next(v for v in progress if v['stage']=='optimization_started');third=next(v for v in progress if v['stage']=='optimizer_iteration' and v['iteration']==3)
utc_s=(parse(third['utc'])-parse(start['utc'])).total_seconds();mono_s=third['elapsed_s']-start['elapsed_s']
source=read(W/'snapshot/source_manifest.json');changes=[];diff=[]
for v in source['files']:
    old=W/'snapshot'/v['path'];new=P/v['path']
    if hashlib.sha256(new.read_bytes()).hexdigest()!=v['sha256']:
        changes.append(v['path']);diff.extend(difflib.unified_diff(old.read_text().splitlines(True),new.read_text().splitlines(True),fromfile='source/'+v['path'],tofile='lambda/'+v['path']))
(W/'migration.patch').write_text(''.join(diff),encoding='utf-8')
baseline=read(run/'baseline/fit_result.json');initial_same_mesh=hashlib.sha256((run/'baseline/results/field/mesh.vol').read_bytes()).hexdigest()==accept['mesh_sha256']
code_compare=[]
for v in rtx['code_integrity']:
    f=run/v['path']
    if f.exists():
        old=pathlib.Path(rtx['source'])/v['path']
        code_compare.append(dict(path=v['path'],same=hashlib.sha256(f.read_bytes()).hexdigest()==v['manifest_sha256'],same_after_newline_normalization=old.read_text(encoding='utf-8-sig')==f.read_text(encoding='utf-8-sig')))
metrics=['mean_mT','weighted_RMS_ppm','residual_RMS_ppm','total_RMS_ppm','J','gz_T_m','gx_T_m']
comparison=[dict(stage=label,**{k:obj[k] for k in metrics}) for label,obj in [('paired_CPU',accept['CPU']['metrics']),('paired_GPU',accept['GPU']['metrics']),('fresh_GPU_initial',baseline),('GPU_after_3_iterations',result['selected'])]]
with (W/'metrics.csv').open('w',newline='') as f:
    wr=csv.DictWriter(f,fieldnames=['stage']+metrics);wr.writeheader();wr.writerows(comparison)
summary=dict(complete=True,scope='Lambda A100 migration, paired initial-state verification and exactly three GPU-adjoint SLSQP iterations; not final convergence certification',
  UTC_completed=ev[-1]['utc'],environment=read(run/'validation/environment.json'),smoke=read(run/'validation/gpu_smoke.json'),
  acceptance={k:accept[k] for k in ['mesh_sha256','DOF','errors','gradient_errors','tolerances']},
  same_mesh_solver_seconds=dict(CPU=accept['CPU']['solver_wall_s'],GPU=accept['GPU']['solver_wall_s'],CPU_over_GPU=accept['CPU']['solver_wall_s']/accept['GPU']['solver_wall_s']),
  same_mesh_solver_timing_s={k:accept[k]['timing_s'] for k in ['CPU','GPU']},
  benchmark=dict(iterations=result['iterations'],gradient_calls=result['gradient_evaluations'],candidate_FEM_evaluations=result['unique_FEM_evaluations'],
      initial={k:baseline[k] for k in metrics},selected={k:result['selected'][k] for k in metrics+['minimum_gap_mm','angles10_deg','nonlinear_residual']},
      termination=result['termination'],first3_UTC_s=utc_s,first3_monotonic_s=mono_s,UTC_monotonic_delta_s=utc_s-mono_s,
      fresh_baseline_same_as_paired_mesh=initial_same_mesh,
      mesh_note='CPU/GPU acceptance uses exactly the same saved mesh SHA256. The subsequent fresh baseline is separately remeshed; serialized legacy-v6.2 versus v6.2.2608 mesh files differ, while DOF and initial objective/mean agree. Do not describe separate remeshing as byte-identical.'),
  resources=dict(sample_interval_s=2,peak_GPU_MiB=peakgpu,peak_subprocess_tree_RSS_GiB=peakrss/2**30,note='Sampled, not allocation-exact peaks; no concurrent FEM jobs'),
  RTX5090_comparison=dict(first3_recorded_UTC_s=rtx['first_three_elapsed_utc_s'],first3_recorded_WSL_monotonic_s=rtx['first_three_elapsed_WSL_monotonic_s'],
      Lambda_over_RTX_elapsed_ratio=utc_s/rtx['first_three_elapsed_utc_s'],initial_mean_delta_mT=baseline['mean_mT']-rtx['baseline']['mean_mT'],
      third_iteration_mean_delta_mT=history[2]['mean_mT']-rtx['first_three_history'][2]['mean_mT'],third_iteration_objective_delta_ppm=history[2]['weighted_RMS_ppm']-rtx['first_three_history'][2]['weighted_RMS_ppm'],
      source_code_comparison=code_compare,caveat=rtx['timing_caveat']+' CPU/platform differ. Comparison with m8a finite differences additionally changes the gradient algorithm.'),
  changed_source_files=changes,timing=timings,
  limitations=['Single run per backend; no repeated distribution of runtimes','GPU adjoint preflight additionally includes CPU solution verification; its whole duration is not GPU-only','No final cold/p5/outer design certification after three iterations','No GPU driver, system Python, OS, security, power or Git changes'])
(W/'benchmark_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print(json.dumps({k:summary[k] for k in ['same_mesh_solver_seconds','benchmark','resources','RTX5090_comparison']},indent=2))
