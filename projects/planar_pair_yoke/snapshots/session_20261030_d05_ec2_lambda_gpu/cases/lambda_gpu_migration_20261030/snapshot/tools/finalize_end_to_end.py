"""One-shot dependency waiter: validate/report after both full runs finish."""
import argparse,json,subprocess,sys,time
import manage

def main():
    p=argparse.ArgumentParser();p.add_argument('--gpu-run',required=True);p.add_argument('--cpu-run',required=True)
    args=p.parse_args();roots=[manage.checked_run(args.gpu_run),manage.checked_run(args.cpu_run)]
    state=roots[0]/'validation/finalizer_status.json'
    manage.write(state,dict(stage='waiting_for_both_optimizations',utc=manage.now()))
    print('Waiting for both complete optimization results before independent verification.',flush=True)
    while True:
        ready=True
        for root in roots:
            path=root/'end_to_end.json'
            if not path.exists():ready=False;continue
            result=manage.read(path)
            if result.get('error'):raise RuntimeError(f'Optimization failed: {root}')
            ready=ready and result.get('complete',False)
        if ready:break
        time.sleep(20)
    flags=['--gpu-run',args.gpu_run,'--cpu-run',args.cpu_run]
    for script in ('validate_end_to_end.py','report_end_to_end.py'):
        manage.write(state,dict(stage=script,utc=manage.now()))
        subprocess.run([sys.executable,'-u','-B',str(manage.ROOT/'tools'/script)]+flags,check=True,cwd=manage.ROOT)
    manage.write(state,dict(stage='complete',utc=manage.now()))

if __name__=='__main__':main()
