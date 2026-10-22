"""Sequential new-height validation, released optimization, final checks, saved-solution plots."""
import datetime,json,os,subprocess,sys,time,traceback
from pathlib import Path
R=Path(__file__).resolve().parents[1]
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def save(q):
    q['updated_utc']=utc();p=R/'pipeline.json.tmp';p.write_text(json.dumps(q,indent=2),encoding='utf-8');os.replace(p,R/'pipeline.json')
stages=['validate_shape.py','check_new_physical_mapping.py','release_optimizer.py','optimize_stage2.py','final_validate.py','draw_final.py']
lock=R/'pipeline.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,json.dumps(dict(pid=os.getpid(),utc=utc())).encode());os.close(fd)
resume='--resume-after-confirmed-termination' in sys.argv
suffix=('_resume_'+str(time.time_ns())) if resume else ''
record=dict(stage='starting',active=True,started_utc=utc(),steps=[],resuming_saved_validation=resume)
try:
    assert not (R/'results/active_evaluation.lock').exists()
    for name in stages:
        path=R/'logs'/('pipeline_'+name.removesuffix('.py')+suffix+'.log')
        record.update(stage='running',current_script=name,current_log=str(path));save(record);t=time.perf_counter()
        print(json.dumps(dict(event='pipeline_step_start',script=name,utc=utc())),flush=True)
        env=os.environ.copy();env.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
        with path.open('x',encoding='utf-8') as out:
            p=subprocess.run([sys.executable,'-B','-u','-X','utf8',str(R/'code'/name)],cwd=str(R),env=env,
                stdout=out,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        row=dict(script=name,exit_code=p.returncode,elapsed_s=time.perf_counter()-t,completed_utc=utc());record['steps'].append(row);save(record);print(json.dumps(row),flush=True)
        if p.returncode:raise RuntimeError(f'{name} failed; preserved log {path}')
    record.update(stage='awaiting_visual_review_and_packaging',active=False,current_script=None);save(record)
except BaseException:
    record.update(stage='failed',active=False,error=traceback.format_exc());save(record)
    (R/'logs'/('pipeline_failure_'+str(time.time_ns())+'.log')).write_text(traceback.format_exc(),encoding='utf-8');raise
finally:lock.unlink()
