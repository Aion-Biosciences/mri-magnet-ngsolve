"""Bounded Lambda migration acceptance and three SLSQP iterations, no continuation."""
import datetime,hashlib,json,os,pathlib,shutil,subprocess,sys,threading,time,traceback
import numpy as np
ROOT=pathlib.Path(__file__).resolve().parent;P=ROOT/'project';PY=ROOT/'env/bin/python';run=P/'runs/lambda_gpu_3iter'
start=time.monotonic();done=threading.Event();stage='starting'
def write(path,value):
    path=pathlib.Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(value,indent=2));tmp.replace(path)
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def event(name,**kw):
    global stage
    stage=name;v=dict(utc=utc(),stage=name,elapsed_s=time.monotonic()-start,**kw);write(ROOT/'pipeline_status.json',v)
    with (ROOT/'pipeline_events.jsonl').open('a') as f:f.write(json.dumps(v)+'\n')
    print(json.dumps(v),flush=True)
def monitor():
    import psutil
    proc=psutil.Process();peak=0
    with (ROOT/'resource_samples.jsonl').open('x') as f:
        while not done.wait(2):
            rows=[]
            for c in proc.children(recursive=True):
                try: rows.append(dict(pid=c.pid,RSS=c.memory_info().rss,CPU_s=sum(c.cpu_times()[:2])))
                except psutil.Error:pass
            rss=sum(r['RSS'] for r in rows);peak=max(peak,rss)
            q=subprocess.run(['nvidia-smi','--query-gpu=memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True)
            f.write(json.dumps(dict(utc=utc(),elapsed_s=time.monotonic()-start,stage=stage,RSS_bytes=rss,peak_RSS_bytes=peak,available_bytes=psutil.virtual_memory().available,GPU_memory_MiB_util_percent=q.stdout.strip(),processes=rows))+'\n');f.flush()
            write(ROOT/'pipeline_heartbeat.json',dict(utc=utc(),stage=stage,peak_RSS_bytes=peak,note='Heartbeat is not numerical progress'))
def execute(label,script,*args):
    event(label);t=time.monotonic()
    env=dict(os.environ);env.update(NGSOLVE_FAST_ENV=str(ROOT/'env'),PYTHONDONTWRITEBYTECODE='1')
    with (ROOT/(label+'.log')).open('x') as log:
        r=subprocess.run(['bash',str(run/'linux_python.sh'),str(script),*args],cwd=P,env=env,stdout=log,stderr=subprocess.STDOUT)
    event(label+'_finished',returncode=r.returncode,seconds=time.monotonic()-t)
    if r.returncode:raise RuntimeError(label+' failed; see corresponding log')
def compare():
    d=run/'results';c=d/'paired_cpu';g=d/'paired_gpu';read=lambda p:json.loads(p.read_text())
    cr=read(c/'result.json');gr=read(g/'result.json');cg=read(c/'gradient.json');gg=read(g/'gradient.json')
    cs=read(c/'settings.json');gs=read(g/'settings.json');assert cs['mesh_sha256']==gs['mesh_sha256'] and cs['DOF']==gs['DOF']
    ca=np.load(c/'ROI.npz');ga=np.load(g/'ROI.npz');assert np.array_equal(ca['weights'],ga['weights']) and np.array_equal(ca['points_mm'],ga['points_mm'])
    errors=dict(ROI_max_component_T=float(np.max(np.abs(ca['B_T']-ga['B_T']))),mean_mT=abs(cr['metrics']['mean_mT']-gr['metrics']['mean_mT']),J=abs(cr['metrics']['J']-gr['metrics']['J']))
    tolerances=dict(ROI_max_component_T=1e-10,mean_mT=1e-8,J=1e-12,gradient_relative_norm=1e-7,nonlinear_residual=1e-12,adjoint_true_residual=1e-9)
    assert all(errors[k]<tolerances[k] for k in errors)
    ge={}
    for k in ['J','mean_T']:
        a=np.array(cg['gradients_per_radian'][k]);b=np.array(gg['gradients_per_radian'][k]);ge[k]=dict(relative_norm=float(np.linalg.norm(a-b)/max(np.linalg.norm(a),1e-30)),max_absolute=float(np.max(np.abs(a-b))))
        assert ge[k]['relative_norm']<tolerances['gradient_relative_norm']
        assert cg['linear'][k]['actual_relative_residual']<1e-9 and gg['linear'][k]['actual_relative_residual']<1e-9
    assert cr['nonlinear_relative_residual']<1e-12 and gr['nonlinear_relative_residual']<1e-12
    result=dict(complete=True,mesh_sha256=cs['mesh_sha256'],DOF=cs['DOF'],errors=errors,gradient_errors=ge,tolerances=tolerances,
      tolerance_rationale='Field tolerances inherited from acceleration/code/compare_results.py; metric tolerances from tools/report_end_to_end.py; 1e-7 gradient relative-norm allowance across two independently converged states, with existing 1e-9 true adjoint residual and same-state CPU/GPU adjoint solution tests unchanged.',
      CPU=cr,GPU=gr,CPU_gradient=cg,GPU_gradient=gg,note='Same saved mesh, zero potential initial state, same double-precision material/accuracy and 8 CPU threads/BLAS1. No concurrent FEM jobs.')
    write(ROOT/'CPU_GPU_acceptance.json',result)
    event('CPU_GPU_acceptance_passed',errors=errors,gradient_errors=ge,CPU_solver_s=cr['solver_wall_s'],GPU_solver_s=gr['solver_wall_s'])
try:
    event('prepare_runs')
    subprocess.run([str(PY),'-B',str(P/'tools/prepare_optimization_benchmark.py'),'--prepare','--gpu-name','lambda_gpu_3iter','--cpu-name','unused_cpu_template'],cwd=P,check=True)
    shutil.copy2(ROOT/'paired_worker.py',run/'code/paired_worker.py')
    spec=json.loads((run/'config/experiment.json').read_text());spec['max_accepted_iterations']=3;spec['resume_from_best']=False
    write(run/'config/experiment.json',spec)
    (run/'linux_python.sh').write_text((run/'linux_python.sh').read_text().replace('CUDA_LIBS="$CUDA_LIBS:$d"','CUDA_LIBS="${CUDA_LIBS:+$CUDA_LIBS:}$d"').replace('"$CUDA_LIBS:${LD_LIBRARY_PATH:-}"','"${CUDA_LIBS}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"'))
    watch=threading.Thread(target=monitor,daemon=True);watch.start()
    execute('environment_probe',run/'code/probe_environment.py')
    execute('gpu_smoke',run/'code/gpu_smoke.py')
    execute('paired_cpu',run/'code/paired_worker.py','--backend','cpu')
    execute('paired_gpu',run/'code/paired_worker.py','--backend','gpu')
    compare()
    execute('fresh_baseline',P/'tools/run_end_to_end.py','--name','lambda_gpu_3iter','--method','gpu-adjoint','--baseline-only')
    execute('optimization_three_iterations',P/'tools/manage.py','optimize','--name','lambda_gpu_3iter')
    result=json.loads((run/'results/optimization_result.json').read_text());assert result['iterations']<=3
    event('complete',iterations=result['iterations'],gradient_evaluations=result['gradient_evaluations'],FEM_evaluations=result['unique_FEM_evaluations'],selected_mean_mT=result['selected']['mean_mT'],selected_weighted_RMS_ppm=result['selected']['weighted_RMS_ppm'],termination=result['termination'],scope='Three-iteration benchmark only; no final optimization or independent final design certification.')
except BaseException:
    write(ROOT/'pipeline_failure.json',dict(utc=utc(),traceback=traceback.format_exc()));event('failed');raise
finally:
    done.set()
    if 'watch' in globals():watch.join()
