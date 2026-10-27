"""Same 24 FD candidates, staged P4/P8/P12/P24. No optimizer or shutdown."""
import json,os,signal,subprocess,time
from pathlib import Path
from benchmark_sweep import dump,utc,stop_group
from compare_fd_batches import compare
from resource_guard import resource_check
BASE=Path(__file__).resolve().parent
def load(p):return json.loads(Path(p).read_text())
def main():
    def stop_signal(signum,frame):raise RuntimeError('Termination signal '+str(signum))
    signal.signal(signal.SIGTERM,stop_signal)
    status=BASE/'results/representative_sequence_status.json'
    if status.exists():raise RuntimeError('Sequence exists; inspect before restarting')
    if load(BASE/'results/fd_sequence_status.json')['stage']!='pilot_complete':raise RuntimeError('Finish the low-P pilot first')
    approved=load(BASE/'results/pilot_quality_review.json')
    if not approved['allow_representative_h0']:raise RuntimeError('Pilot h/quality review did not allow escalation')
    plan=load(BASE/'representative_plan.json');variables=plan['variables'];completed=[];process=None;started=time.monotonic()
    try:
        for P,T in plan['planned_settings']:
            tag=f'representative_p{P}_t{T}_h0';guard=resource_check(P,T)
            dump(BASE/'results'/(tag+'_admission.json'),guard)
            if not guard['passed']:raise RuntimeError('Admission check failed for '+tag+': '+str(guard))
            args=[str(BASE/'env/bin/python'),'-B',str(BASE/'fd_batch.py'),'--tag',tag,'--warm',
                '--processes',str(P),'--threads',str(T),'--step-index','0','--variables']+list(map(str,variables))
            if completed:args+=['--previous-batch',completed[-1],'--compare-to',completed[0]]
            with (BASE/'logs'/('sequence_'+tag+'.log')).open('xb') as f:
                process=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True,cwd=BASE)
                batch_started=time.monotonic()
                while process.poll() is None:
                    dump(status,{'utc':utc(),'stage':'running','controller_PID':os.getpid(),'batch_PID':process.pid,
                        'batch':tag,'completed_batches':completed,'elapsed_s':time.monotonic()-started})
                    if time.monotonic()-batch_started>24/P*7200+600:raise RuntimeError('Batch watchdog time limit')
                    if (BASE/'STOP_COMPUTE').exists():raise RuntimeError('STOP_COMPUTE requested')
                    try:process.wait(timeout=10)
                    except subprocess.TimeoutExpired:pass
            if process.returncode:raise RuntimeError('FD batch failed: '+tag)
            subprocess.run([str(BASE/'env/bin/python'),'-B',str(BASE/'postprocess_fd_fields.py'),'--fd-tag',tag],
                check=True,timeout=300,cwd=BASE)
            if completed:compare(completed[0],tag)
            completed.append(tag)
        check32=resource_check(32,1)
        dump(BASE/'results/representative_p32_t1_admission_only.json',check32)
        dump(status,{'utc':utc(),'stage':'representative_complete','completed_batches':completed,
            'elapsed_s':time.monotonic()-started,'PDE_jobs_per_setting':24,'optimization_started':False,
            'P32_executed':False,'P32_admission':check32,
            'next':'Return measured throughput, numerical comparison, limits, and zero running workers. Optimization still pending user condition selection.'})
    except BaseException as exc:
        if process and process.poll() is None:stop_group(process)
        dump(status,{'utc':utc(),'stage':'failed','error':repr(exc),'completed_batches':completed})
        raise
if __name__=='__main__':main()
