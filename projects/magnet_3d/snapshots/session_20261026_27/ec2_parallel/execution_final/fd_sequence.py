"""Initial low-concurrency FD experiments. No optimization or shutdown operations."""
import argparse,json,os,signal,subprocess,time
from pathlib import Path
from benchmark_sweep import dump,utc,stop_group
from compare_fd_batches import compare
BASE=Path(__file__).resolve().parent
def main():
    def stop_signal(signum,frame):raise RuntimeError('Termination signal '+str(signum))
    signal.signal(signal.SIGTERM,stop_signal)
    p=argparse.ArgumentParser();p.add_argument('--threads',type=int,required=True);a=p.parse_args()
    if a.threads not in (1,2,4,8):raise RuntimeError('Invalid thread count')
    prefix='pilot_t'+str(a.threads)
    status=BASE/'results/fd_sequence_status.json'
    if status.exists():raise RuntimeError('Sequence already launched; inspect existing state before resuming')
    if json.loads((BASE/'results/sweep_status.json').read_text())['stage']!='cold_sweep_complete':raise RuntimeError('Finish cold thread sweep first')
    rows=[('cold_p1_h0',1,False,0),('warm_p1_h0',1,True,0),('warm_p2_h0',2,True,0),
          ('warm_p4_h0',4,True,0),('warm_p4_h1',4,True,1),('warm_p4_h2',4,True,2)]
    completed=[];process=None;started=time.monotonic()
    try:
        for suffix,P,warm,h in rows:
            tag=prefix+'_'+suffix
            args=[str(BASE/'env/bin/python'),'-B',str(BASE/'fd_batch.py'),'--tag',tag,
                '--processes',str(P),'--threads',str(a.threads),'--step-index',str(h),'--variables','0','21']
            if warm:args+=['--warm']
            if warm and P>1 and h==0:args+=['--compare-to',prefix+'_warm_p1_h0']
            with (BASE/'logs'/('fd_sequence_'+tag+'.log')).open('xb') as f:
                process=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True,cwd=BASE)
                batch_start=time.monotonic()
                while process.poll() is None:
                    dump(status,{'utc':utc(),'stage':'running','controller_PID':os.getpid(),'batch_PID':process.pid,
                        'batch':tag,'completed_batches':completed,'elapsed_s':time.monotonic()-started})
                    if time.monotonic()-batch_start>4*7200+300:raise RuntimeError('Batch watchdog time limit')
                    if (BASE/'STOP_COMPUTE').exists():raise RuntimeError('STOP_COMPUTE requested')
                    try:process.wait(timeout=10)
                    except subprocess.TimeoutExpired:pass
            if process.returncode:raise RuntimeError('FD batch failed: '+tag)
            post=[str(BASE/'env/bin/python'),'-B',str(BASE/'postprocess_fd_fields.py'),'--fd-tag',tag]
            subprocess.run(post,check=True,timeout=300,cwd=BASE)
            if warm and h==0:
                reference=prefix+('_cold_p1_h0' if P==1 else '_warm_p1_h0')
                compare(reference,tag)
            completed.append(tag)
            dump(status,{'utc':utc(),'stage':'batch_complete','batch':tag,'completed_batches':completed})
        dump(status,{'utc':utc(),'stage':'pilot_complete','completed_batches':completed,
            'elapsed_s':time.monotonic()-started,'optimization_started':False,
            'next':'Review h-sensitivity and numerical quality before increasing process count or running full-gradient batches.'})
    except BaseException as exc:
        if process and process.poll() is None:stop_group(process)
        dump(status,{'utc':utc(),'stage':'failed','error':repr(exc),'completed_batches':completed})
        raise
if __name__=='__main__':main()
