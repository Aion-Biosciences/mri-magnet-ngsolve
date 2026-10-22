"""Sequential owned subprocesses, flush logs; no silent restart or concurrent solver."""
import datetime,json,os,subprocess,sys,time,traceback
from pathlib import Path
R=Path(__file__).resolve().parents[1]
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def state(**kw):(R/'control/pipeline_state.json').write_text(json.dumps(dict(updated_utc=utc(),**kw),indent=2),encoding='utf-8')
stages=sys.argv[1:] or ['initialize_geometry.py','validate_new_geometry.py','run8.py']
assert all(s in ['initialize_geometry.py','validate_new_geometry.py','run8.py','validate_final8.py'] for s in stages)
lock=R/'control/solver_active.lock'
with lock.open('x',encoding='utf-8') as f:f.write(json.dumps(dict(pid=os.getpid(),start_utc=utc(),stages=stages)))
started=time.perf_counter();current=None
try:
    env=os.environ.copy()
    for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:env[k]='1'
    env['PYTHONDONTWRITEBYTECODE']='1';env['PYTHONIOENCODING']='utf-8'
    for current in stages:
        state(active=True,stage=current,controller_pid=os.getpid(),elapsed_s=time.perf_counter()-started)
        print(json.dumps(dict(event='pipeline_stage_start',stage=current,utc=utc())),flush=True)
        t=time.perf_counter()
        with (R/'logs'/(current+'.stdout.log')).open('x',encoding='utf-8') as log:
            proc=subprocess.Popen([sys.executable,'-B','-u','-X','utf8',str(R/'code'/current)],cwd=str(R),env=env,
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',
                creationflags=(subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS) if os.name=='nt' else 0)
            for line in proc.stdout:log.write(line);log.flush();print(line,end='',flush=True)
            code=proc.wait()
        with (R/'logs/pipeline_timings.jsonl').open('a',encoding='utf-8') as f:
            f.write(json.dumps(dict(stage=current,exit_code=code,wall_s=time.perf_counter()-t,utc=utc()))+'\n')
        if code:raise RuntimeError(f'{current} exited {code}; inspect preserved stdout/raw failure log')
    state(active=False,stage='requested_pipeline_complete',completed_stages=stages,elapsed_s=time.perf_counter()-started)
except BaseException:
    state(active=False,stage='failed',failed_stage=current,elapsed_s=time.perf_counter()-started,error=traceback.format_exc())
    raise
finally:
    lock.unlink()
