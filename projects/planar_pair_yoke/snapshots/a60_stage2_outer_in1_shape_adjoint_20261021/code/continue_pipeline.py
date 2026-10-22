"""After the owned validation session exits, run approved phases sequentially.
This is a controller for this current run, not a recurring or scheduled job.
"""
import datetime,json,os,subprocess,sys,time,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def save(value):
    value.update(updated_utc=utc(),controller_pid=os.getpid());tmp=ROOT/'pipeline.json.tmp';tmp.write_text(json.dumps(value,indent=2),encoding='utf-8');os.replace(tmp,ROOT/'pipeline.json')
def main():
    marker=ROOT/'validation/shape_gradient_validation.json'
    if not marker.exists() or json.loads(marker.read_text()).get('passed') is not True:raise RuntimeError('No completed successful validation record; no optimization launched')
    record={'stage':'completed_validation_confirmed','started_utc':utc(),'steps':[]};save(record);print(json.dumps(record),flush=True)
    for script in ['check_physical_mapping.py','release_optimizer.py','optimize_stage2.py','final_validate.py','draw_final.py']:
        record.update(stage='running',current_script=script);save(record);start=time.perf_counter();path=ROOT/'logs'/('pipeline_'+script.removesuffix('.py')+'.log')
        if path.exists():raise RuntimeError('Prior pipeline step log exists; inspect before any retry: '+str(path))
        print(json.dumps({'utc':utc(),'event':'pipeline_step_start','script':script,'log':str(path)}),flush=True)
        env=os.environ.copy();env.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
        with path.open('w',encoding='utf-8') as out:
            run=subprocess.run([sys.executable,'-B','-u','-X','utf8',str(ROOT/'code'/script)],cwd=str(ROOT),env=env,stdout=out,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        step=dict(script=script,returncode=run.returncode,elapsed_s=time.perf_counter()-start,log=str(path),completed_utc=utc());record['steps'].append(step);save(record);print(json.dumps(step),flush=True)
        if run.returncode:raise RuntimeError('Pipeline stopped on failed step: '+script+'; inspect '+str(path))
    record.update(stage='awaiting_visual_review_and_packaging',current_script=None);save(record);print(json.dumps(record),flush=True)
if __name__=='__main__':
    lock=ROOT/'pipeline.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,json.dumps({'pid':os.getpid(),'utc':utc()}).encode());os.close(fd)
    try:main()
    except BaseException as exc:
        failure='logs/pipeline_failure_'+str(time.time_ns())+'.log';save({'stage':'failed','error':str(exc),'failure_log':failure});(ROOT/failure).write_text(traceback.format_exc(),encoding='utf-8');raise
    finally:lock.unlink()
