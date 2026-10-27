"""Continue the authorized FD experiment after all pilot numerical gates pass."""
import json,os,signal,subprocess,time
from pathlib import Path
from benchmark_sweep import dump,utc,stop_group
from review_pilot_quality import review
BASE=Path(__file__).resolve().parent
def main():
    def stop_signal(signum,frame):raise RuntimeError('Termination signal '+str(signum))
    signal.signal(signal.SIGTERM,stop_signal)
    status=BASE/'results/fd_continuation_status.json';started=time.monotonic();process=None
    if status.exists():raise RuntimeError('Continuation already exists')
    try:
        while True:
            pilot=json.loads((BASE/'results/fd_sequence_status.json').read_text())
            if pilot['stage']=='pilot_complete':break
            if pilot['stage']=='failed':raise RuntimeError('Pilot failed: '+str(pilot))
            if time.monotonic()-started>7200:raise RuntimeError('Pilot continuation wait exceeded 2 hours; inspect')
            if (BASE/'STOP_COMPUTE').exists():raise RuntimeError('STOP_COMPUTE requested')
            dump(status,{'utc':utc(),'stage':'waiting_for_pilot','PID':os.getpid(),'pilot_batch':pilot.get('batch'),
                'elapsed_s':time.monotonic()-started})
            time.sleep(10)
        review()
        if not json.loads((BASE/'results/pilot_quality_review.json').read_text())['allow_representative_h0']:
            raise RuntimeError('Pilot numerical gate failed')
        if (BASE/'results/representative_sequence_status.json').exists() or (BASE/'representative_sequence.pid').exists():
            raise RuntimeError('Representative sequence exists; do not duplicate')
        with (BASE/'logs/representative_controller.log').open('xb') as f:
            process=subprocess.Popen([str(BASE/'env/bin/python'),'-B',str(BASE/'representative_sequence.py')],
                stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True,cwd=BASE)
            (BASE/'representative_sequence.pid').write_text(str(process.pid)+'\n')
            while process.poll() is None:
                dump(status,{'utc':utc(),'stage':'representative_running','PID':os.getpid(),
                    'representative_PID':process.pid,'elapsed_s':time.monotonic()-started})
                if (BASE/'STOP_COMPUTE').exists():raise RuntimeError('STOP_COMPUTE requested')
                try:process.wait(timeout=10)
                except subprocess.TimeoutExpired:pass
        if process.returncode:raise RuntimeError('Representative supervisor failed; inspect its status/log')
        dump(status,{'utc':utc(),'stage':'FD_complete','elapsed_s':time.monotonic()-started,
            'optimizer_started':False,'shutdown_performed':False,
            'next':'Return FD results and running-job check. Optimization conditions are still pending; do not broaden the work.'})
    except BaseException as exc:
        if process and process.poll() is None:stop_group(process)
        dump(status,{'utc':utc(),'stage':'blocked_or_failed','error':repr(exc),'elapsed_s':time.monotonic()-started})
        raise
if __name__=='__main__':main()
