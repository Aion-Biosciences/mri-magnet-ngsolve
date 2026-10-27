"""Guarded process-throughput experiment using identical actual-design FD tasks.

Requires the cold sweep to have finished. Does not run optimization or choose a
3D stationary-point constraint. Raw spatial gradients at z=90 are diagnostics.
"""
import argparse,fcntl,hashlib,json,os,signal,subprocess,time
from pathlib import Path
for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[key]='1'
import numpy as np
import psutil
from fd_plan import load,make_plan,apply_components
from benchmark_sweep import dump,sha,utc
BASE=Path(__file__).resolve().parent;CASE=BASE/'case'

def values(result):
    return np.array([g['gradient_uT_per_mm'] for g in result['point_gradient90']])

def terminate(p):
    if p.poll() is None:
        os.killpg(p.pid,signal.SIGTERM)
        try:p.wait(timeout=15)
        except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=15)

def main():
    def stop_signal(signum,frame):raise RuntimeError('Termination signal '+str(signum))
    signal.signal(signal.SIGTERM,stop_signal)
    ap=argparse.ArgumentParser()
    ap.add_argument('--tag',required=True);ap.add_argument('--processes',type=int,default=1)
    ap.add_argument('--threads',type=int,default=1);ap.add_argument('--step-index',type=int,default=0)
    ap.add_argument('--variables',type=int,nargs='+',default=[0,21]);ap.add_argument('--warm',action='store_true')
    ap.add_argument('--previous-batch');ap.add_argument('--compare-to');ap.add_argument('--timeout-s',type=int,default=7200)
    a=ap.parse_args();P,T=a.processes,a.threads
    lock=(BASE/'fd_benchmark.lock').open('a')
    fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    if not a.tag.replace('_','').isalnum():ap.error('Tag must be letters/numbers/underscore')
    if P<1 or P>32 or T not in (1,2,4,8) or P*T>48:ap.error('Require 1<=P<=32, T=1/2/4/8, P*T<=48')
    if len(set(a.variables))!=len(a.variables) or not all(0<=v<42 for v in a.variables):ap.error('Distinct variables 0..41 required')
    if not 0<=a.step_index<3:ap.error('step-index must be 0, 1, or 2')
    sweep=load(BASE/'results/sweep_status.json')
    if sweep['stage']!='cold_sweep_complete':raise RuntimeError('Complete and verify the cold sweep first; avoid timing interference')
    contract=load(BASE/'baseline_contract.json')
    if sha(CASE/'runs/reference_mesh/mesh.vol')!=contract['mesh_sha256']:raise RuntimeError('Frozen mesh changed')
    if sha(CASE/'config/case3d.json')!=contract['config_sha256']:raise RuntimeError('Frozen config changed')
    base_dir=CASE/'runs/cold_lf_t1_r1';base_result=load(base_dir/'result.json')
    replicate=load(CASE/'runs/cold_lf_t1_r2/result.json')
    if not base_result['complete'] or not replicate['complete']:raise RuntimeError('Cold replicas missing')
    cold_rows=load(BASE/'results/sweep_completed.json')
    peak=max(row['external']['peak_process_tree_RSS_bytes'] for row in cold_rows if row['external']['threads']==T)
    budget=max(peak*1.35,4*2**30)
    if psutil.virtual_memory().available<64*2**30+P*budget:raise RuntimeError('Insufficient measured-memory margin')
    plan=make_plan(load(CASE/'config/case3d.json'),load(CASE/'inputs_2d/best.json'),[1e-3,3e-4,1e-4])
    batch=plan['batches'][a.step_index]
    derivatives=[d for d in batch['derivatives'] if d['variable'] in a.variables]
    jobs=[j for j in batch['jobs'] if j['variable'] in a.variables]
    if P>len(jobs):raise RuntimeError('Need at least P tasks to measure the requested process count')
    task_contract={'variables':a.variables,'h':batch['requested_h'],'jobs':jobs,'derivatives':derivatives,
                   'initial_state':'fixed_converged_base' if a.warm else 'zero',
                   'mesh_sha256':contract['mesh_sha256'],'config_sha256':contract['config_sha256']}
    fingerprint=hashlib.sha256(json.dumps(task_contract,sort_keys=True).encode()).hexdigest()
    if P>4:
        if not a.previous_batch:raise RuntimeError('Higher P requires a completed lower-P batch')
        prev=load(BASE/'results/fd'/a.previous_batch/'result.json')
        if not prev['completed'] or prev['processes']<P/2 or prev['processes']>=P:raise RuntimeError('Increase P by at most 2x from a successful batch')
        if prev['task_fingerprint']!=fingerprint:raise RuntimeError('Keep the same task list while increasing P')
    prior=None
    if a.compare_to:
        prior=load(BASE/'results/fd'/a.compare_to/'result.json')
        if prior['task_fingerprint']!=fingerprint:raise RuntimeError('Parallel comparison must use identical task definitions')
    out=BASE/'results/fd'/a.tag;out.mkdir(parents=True,exist_ok=False)
    dump(out/'plan.json',{'utc':utc(),'task_fingerprint':fingerprint,'tasks':task_contract,'processes':P,'threads':T,
                         'predicted_worker_memory_bytes':budget,'original_mesh_preserved':True})
    warm=base_dir/'potential.sol' if a.warm else None
    if warm and not warm.is_file():raise RuntimeError('Converged baseline potential required')
    pending=list(jobs);running={};done={};started=time.monotonic();total_peak=0
    cfg=load(CASE/'config/case3d.json')
    try:
        while pending or running:
            free_slots=[s for s in range(P) if s not in running]
            for slot in free_slots:
                if not pending:break
                job=pending.pop(0);jobkey=job['id'].replace('+','p').replace('-','m')
                run_tag='fd_'+a.tag+'_'+jobkey
                config=out/(jobkey+'_config.json');dump(config,apply_components(cfg,job['components']))
                # Observed topology: NUMA 0 physical CPUs 0..23, NUMA 1 CPUs 24..47.
                # Alternate process groups between nodes; never use SMT siblings 48..95.
                cpu_start=(slot%2)*24+(slot//2)*T
                cpus=list(range(cpu_start,cpu_start+T));logpath=out/(jobkey+'.log')
                cmd=['taskset','-c',','.join(map(str,cpus))]
                if Path('/usr/bin/time').exists():cmd+=['/usr/bin/time','-v','-o',str(out/(jobkey+'_time.txt'))]
                cmd +=[str(BASE/'env/bin/python'),'-B',str(CASE/'code/forward3d_portable.py'),'--tag',run_tag,
                       '--threads',str(T),'--order','4','--config',str(config),'--mesh-from','reference_mesh',
                       '--timeout-s',str(a.timeout_s)]
                if warm:cmd+=['--warm-from',str(warm)]
                with logpath.open('wb') as log:
                    proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True,cwd=BASE)
                running[slot]={'p':proc,'job':job,'tag':run_tag,'start':time.monotonic(),'peak':0,'cpus':cpus}
            rss_total=0
            for slot,run in list(running.items()):
                p=run['p'];elapsed=time.monotonic()-run['start']
                if p.poll() is None:
                    try:
                        parent=psutil.Process(p.pid)
                        rss=sum(q.memory_info().rss for q in [parent]+parent.children(recursive=True) if q.is_running())
                    except psutil.NoSuchProcess:rss=0
                    run['peak']=max(run['peak'],rss);rss_total+=rss
                    if elapsed>a.timeout_s+15 or run['peak']>24*2**30:raise RuntimeError('Worker time/memory guard: '+run['tag'])
                else:
                    if p.returncode:raise RuntimeError('Worker failed: '+run['tag']+' code '+str(p.returncode))
                    result=load(CASE/'runs'/run['tag']/'result.json')
                    if not result['complete'] or result['nonlinear_relative_residual']>=1e-12:raise RuntimeError('Convergence quality failed')
                    if result['DOF']!=contract['DOF'] or result['elements']!=contract['elements']:raise RuntimeError('Discretization changed')
                    done[run['job']['id']]={'result':result,'external_s':elapsed,'peak_tree_RSS_bytes':run['peak'],'CPUs':run['cpus']}
                    dump(out/'completed_jobs.json',done);del running[slot]
            total_peak=max(total_peak,rss_total)
            available=psutil.virtual_memory().available
            dump(out/'status.json',{'utc':utc(),'running':{str(s):{'PID':r['p'].pid,'tag':r['tag'],'elapsed_s':time.monotonic()-r['start']} for s,r in running.items()},
                                  'completed_jobs':len(done),'pending_jobs':len(pending),'peak_tree_sum_bytes':total_peak,'host_available_bytes':available})
            if available<64*2**30:raise RuntimeError('Host memory reserve violated')
            if (BASE/'STOP_COMPUTE').exists():raise RuntimeError('STOP_COMPUTE requested')
            if pending or running:time.sleep(2)
        G={j:values(r['result']) for j,r in done.items()};G['base']=values(base_result)
        jac={str(d['variable']):sum(w*G[j] for j,w in zip(d['job_ids'],d['weights'])).tolist() for d in derivatives}
        noise=np.abs(values(replicate)-values(base_result))
        bounds={str(d['variable']):(noise*sum(abs(w) for w in d['weights'])).tolist() for d in derivatives}
        comparison=None
        if prior:
            differences={v:(np.array(jac[v])-np.array(prior['point_gradient_Jacobian_uT_per_mm_per_q'][v])).tolist() for v in jac}
            comparison={'reference':a.compare_to,'Jacobian_differences':differences,
                        'max_absolute_Jacobian_difference':max(float(np.max(np.abs(d))) for d in differences.values()),
                        'interpretation':'Compare against observed cold-repeat noise and h-convergence; equality alone does not certify discretization error.'}
        result={'completed':True,'utc':utc(),'processes':P,'threads':T,'PDE_jobs':len(jobs),'elapsed_s':time.monotonic()-started,
                'task_fingerprint':fingerprint,'warm_start':bool(warm),'warm_state_sha256':sha(warm) if warm else None,
                'point_half_steps_mm':plan['point_half_steps_mm'],'variables':a.variables,'component_step':batch['requested_h'],
                'point_gradient_Jacobian_uT_per_mm_per_q':jac,'cold_repeat_noise_amplification_indicator':bounds,
                'peak_concurrent_tree_RSS_bytes':total_peak,'jobs_per_hour':len(jobs)/(time.monotonic()-started)*3600,
                'parallel_comparison':comparison,'numeric_quality_certified':False,
                'remaining_quality_checks':'h-convergence, spatial-gradient noise, identical-candidate cold/warm; no 3D constraint selection implied'}
        dump(out/'result.json',result)
        dump(out/'status.json',{'utc':utc(),'stage':'complete','running':{},'PDE_jobs':len(jobs)})
        print(json.dumps(result),flush=True)
    except BaseException as exc:
        for run in running.values():terminate(run['p'])
        dump(out/'failure.json',{'utc':utc(),'error':repr(exc),'completed_jobs':len(done),'elapsed_s':time.monotonic()-started})
        dump(out/'status.json',{'utc':utc(),'stage':'failed','running':{},'error':repr(exc)})
        raise

if __name__=='__main__':main()
