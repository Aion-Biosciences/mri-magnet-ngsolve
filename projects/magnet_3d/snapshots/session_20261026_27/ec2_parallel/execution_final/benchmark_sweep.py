"""Bounded, resumable, sequential cold-PDE sweep on the exact frozen reference mesh."""
import argparse,csv,datetime,hashlib,json,os,signal,subprocess,time
from pathlib import Path
import psutil
BASE=Path(__file__).resolve().parent;CASE=BASE/'case'
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def dump(path,data):
    path=Path(path);tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n');os.replace(tmp,path)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def stop_group(p):
    if p.poll() is None:
        os.killpg(p.pid,signal.SIGTERM)
        try:p.wait(timeout=15)
        except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait(timeout=15)
def validate(result,contract):
    if not result.get('complete'):raise RuntimeError('Solver did not complete')
    if result['DOF']!=contract['DOF'] or result['elements']!=contract['elements']:raise RuntimeError('Discretization changed')
    if result['nonlinear_relative_residual']>=contract['nonlinear_relative_residual_limit']:raise RuntimeError('Nonlinear convergence gate failed')
    gates=contract['initial_reproduction_gates']
    errors={'relative_center_difference':abs(result['center_Bnorm_mT']/contract['reference_center_mT']-1),
        'relative_ROI_mean_difference':abs(result['ROI90']['mean_mT']/contract['reference_ROI90']['mean_mT']-1),
        'absolute_CV_ppm_difference':abs(result['ROI90']['CV_ppm']-contract['reference_ROI90']['CV_ppm'])}
    if any(errors[k]>gates[k] for k in errors):raise RuntimeError('Reference reproduction gate failed: '+str(errors))
    return errors
def run_one(tag,threads,contract,timeout):
    logdir=BASE/'logs';logdir.mkdir(exist_ok=True)
    out=CASE/'runs'/tag
    if (out/'result.json').exists():
        result=json.loads((out/'result.json').read_text());validate(result,contract)
        return result,json.loads((BASE/'results'/f'{tag}_external.json').read_text())
    if out.exists():raise RuntimeError('Incomplete run exists; inspect, preserve, and use a new tag: '+tag)
    if sha(CASE/'runs/reference_mesh/mesh.vol')!=contract['mesh_sha256']:raise RuntimeError('Reference mesh changed')
    if sha(CASE/'config/case3d.json')!=contract['config_sha256']:raise RuntimeError('Config changed')
    if psutil.virtual_memory().available<(64+24)*2**30:raise RuntimeError('Not enough available memory for one guarded worker')
    cpus=list(range(threads))
    cmd=['taskset','-c',','.join(map(str,cpus))]
    if Path('/usr/bin/time').exists():cmd+=['/usr/bin/time','-v','-o',str(logdir/(tag+'_time.txt'))]
    cmd += [str(BASE/'env/bin/python'),'-B',str(CASE/'code/forward3d_portable.py'),
            '--tag',tag,'--order','4','--threads',str(threads),'--mesh-from','reference_mesh','--timeout-s',str(timeout)]
    started=time.monotonic();peak=0;reason=None
    with (logdir/(tag+'.log')).open('wb') as log:
        p=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True,cwd=BASE)
        try:
            while p.poll() is None:
                elapsed=time.monotonic()-started
                try:
                    proc=psutil.Process(p.pid);procs=[proc]+proc.children(recursive=True)
                    rss=sum(q.memory_info().rss for q in procs if q.is_running())
                    peak=max(peak,rss)
                except (psutil.NoSuchProcess,psutil.AccessDenied):rss=0
                available=psutil.virtual_memory().available
                live={'utc':utc(),'stage':'cold_sweep','tag':tag,'PID':p.pid,'threads':threads,'CPUs':cpus,
                      'elapsed_s':elapsed,'current_tree_RSS_bytes':rss,'peak_tree_RSS_bytes':peak,'host_available_bytes':available,
                      'timeout_s':timeout,'log':str(logdir/(tag+'.log'))}
                dump(BASE/'results/sweep_status.json',live)
                if elapsed>timeout+15:reason='walltime exceeded'
                elif peak>24*2**30:reason='worker memory exceeded'
                elif available<64*2**30:reason='host reserve violated'
                elif (BASE/'STOP_COMPUTE').exists():reason='STOP_COMPUTE requested'
                if reason:stop_group(p);break
                time.sleep(2)
        finally:
            if p.poll() is None:stop_group(p)
    external={'utc':utc(),'tag':tag,'threads':threads,'cpu_affinity':cpus,'initial_state':'zero',
        'mesh_mode':'same reference mesh loaded','BLAS_threads':1,'external_wall_s':time.monotonic()-started,
        'peak_process_tree_RSS_bytes':peak,'RSS_measurement':'2-second sum of process tree; /usr/bin/time OS high-water log if available',
        'returncode':p.returncode,'stop_reason':reason}
    dump(BASE/'results'/f'{tag}_external.json',external)
    if p.returncode or reason:raise RuntimeError('Worker failed: '+str(external))
    result=json.loads((out/'result.json').read_text());external['reference_errors']=validate(result,contract)
    dump(BASE/'results'/f'{tag}_external.json',external)
    return result,external
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--prefix',default='cold');ap.add_argument('--timeout-s',type=float,default=7200)
    ap.add_argument('--single-baseline',action='store_true');args=ap.parse_args()
    if not json.loads((BASE/'results/headless_test.json').read_text()).get('passed'):raise RuntimeError('Headless test required')
    contract=json.loads((BASE/'baseline_contract.json').read_text())
    plan=[('t1_r1',1),('t1_r2',1),('t2_r1',2),('t4_r1',4),('t8_r1',8)]
    if args.single_baseline:plan=plan[:1]
    results=[]
    try:
        for name,threads in plan:
            result,external=run_one(args.prefix+'_'+name,threads,contract,args.timeout_s)
            results.append({'result':result,'external':external})
            dump(BASE/'results/sweep_completed.json',results)
            if len(results)==1:
                dump(BASE/'results/first_measurement_estimate.json',{'first_EC2_wall_s':external['external_wall_s'],
                     'remaining_sweep_runs':len(plan)-1,'same_time_per_run_planning_s':external['external_wall_s']*(len(plan)-1),
                     'meaning':'Planning reference only; higher thread counts can be faster or slower. FD and optimization excluded.'})
            with (BASE/'results/scaling_results.csv').open('w',newline='') as f:
                w=csv.writer(f);w.writerow(['tag','threads','external_s','Python_entry_s','speedup_vs_first_t1','peak_tree_GiB','center_mT','mean_mT','CV_ppm','Newton_updates','CG_iterations'])
                for row in results:
                    r,e=row['result'],row['external'];w.writerow([r['tag'],e['threads'],e['external_wall_s'],r['Python_entry_total_s'],
                        results[0]['external']['external_wall_s']/e['external_wall_s'],e['peak_process_tree_RSS_bytes']/2**30,r['center_Bnorm_mT'],r['ROI90']['mean_mT'],r['ROI90']['CV_ppm'],r['Newton_updates'],r['CG_iterations_total']])
        dump(BASE/'results/sweep_status.json',{'utc':utc(),'stage':'cold_sweep_complete','running_PID':None,'runs':len(results)})
    except Exception as e:
        dump(BASE/'results/sweep_status.json',{'utc':utc(),'stage':'cold_sweep_failed','running_PID':None,'error':repr(e),'completed_runs':len(results)})
        raise
if __name__=='__main__':main()
