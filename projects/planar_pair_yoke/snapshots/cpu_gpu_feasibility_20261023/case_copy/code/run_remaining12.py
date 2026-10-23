"""Single owned optimizer -> final checks -> drawing pipeline after reviewed release."""
import json,os,subprocess,sys,time,traceback
from telemetry import ROOT,emit,status
from stop_control import check_stop
def main():
    check_stop()
    assert not (ROOT/'preparation.lock').exists(),'Preparation still owns the run'
    assert json.loads((ROOT/'validation/gradient12.json').read_text())['passed']
    lock=ROOT/'remaining.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,json.dumps(dict(pid=os.getpid())).encode());os.close(fd)
    try:
        for script in ['optimize12.py','final_validate12.py','draw12.py']:
            check_stop();emit('remaining_stage_start',script=script)
            p=subprocess.run([sys.executable,'-B','-u','-X','utf8',str(ROOT/'code'/script)],cwd=str(ROOT))
            if p.returncode:raise RuntimeError(f'{script} exited {p.returncode}; no later stage started')
        status(stage='saved_pending_visual_review',active=False);emit('remaining12_complete_visual_review_pending')
    finally:lock.unlink()
if __name__=='__main__':
    try:main()
    except BaseException:
        (ROOT/'logs'/('remaining12_failure_'+str(time.time_ns())+'.log')).write_text(traceback.format_exc(),encoding='utf-8');raise
