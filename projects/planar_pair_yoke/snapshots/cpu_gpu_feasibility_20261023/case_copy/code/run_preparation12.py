"""One owned sequential preparation pipeline; no optimizer launch here."""
import os,sys,json,subprocess,time,traceback
from telemetry import ROOT,emit,status
from stop_control import check_stop
def main():
    lock=ROOT/'preparation.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,json.dumps(dict(pid=os.getpid())).encode());os.close(fd)
    try:
        for script in ['geometry_tests12.py','smooth_face_tests12.py','objective_smoke.py','initial12.py','validate12.py']:
            check_stop();emit('preparation_stage_start',script=script)
            result=subprocess.run([sys.executable,'-B','-u','-X','utf8',str(ROOT/'code'/script)],cwd=str(ROOT))
            if result.returncode:raise RuntimeError(f'{script} exited {result.returncode}; no subsequent stage started')
        emit('preparation12_complete_optimizer_not_started')
    finally:lock.unlink()
if __name__=='__main__':
    try:main()
    except BaseException:
        (ROOT/'logs'/('preparation_failure_'+str(time.time_ns())+'.log')).write_text(traceback.format_exc(),encoding='utf-8');raise
