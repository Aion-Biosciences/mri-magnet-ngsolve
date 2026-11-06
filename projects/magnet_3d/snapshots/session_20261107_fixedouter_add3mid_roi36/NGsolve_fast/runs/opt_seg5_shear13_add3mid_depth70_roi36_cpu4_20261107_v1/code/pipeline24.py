"""Sequential optimization and independent verification; no duplicate validation."""
import datetime,hashlib,json,os,subprocess,sys,time,traceback
from pathlib import Path
R=Path(__file__).resolve().parents[1]
utc=lambda:datetime.datetime.now(datetime.timezone.utc).isoformat()
def save(p,d):p.write_text(json.dumps(d,indent=2)+'\n')
start=time.monotonic();record=dict(start_utc=utc(),pid=os.getpid(),steps=[],optimization_iterations_limit=30)
cpu=json.loads((R/'validation/CPU_parallel_comparison.json').read_text())
assert cpu['passed'] and cpu['completed'] and cpu['selected_threads']>1
record['CPU_threads']=cpu['selected_threads']
record['CPU_benchmark']='validation/CPU_parallel_comparison.json'
with (R/'pipeline.lock').open('x') as f:json.dump(record,f)
def step(name,script,*args):
    row=dict(name=name,start_utc=utc(),script=script,args=list(args),source_SHA256=hashlib.sha256((R/'code'/script).read_bytes()).hexdigest())
    save(R/'status_pipeline.json',row);print(json.dumps(row),flush=True);t=time.monotonic()
    with (R/'logs'/(name+'_console.log')).open('x') as out:
        p=subprocess.Popen([sys.executable,'-u','-B',str(R/'code'/script),*args],cwd=R,stdout=out,stderr=subprocess.STDOUT)
        row['child_pid']=p.pid;save(R/'status_pipeline.json',row);rc=p.wait()
    row.update(returncode=rc,end_utc=utc(),wall_s=time.monotonic()-t);record['steps'].append(row);save(R/'pipeline_summary.json',record)
    if rc:raise RuntimeError(f'{name} failed; inspect preserved logs')
try:
    # Geometry and kinematics are preflighted separately with one CPU thread.
    assert json.loads((R/'validation/preparation.json').read_text())['passed']
    assert json.loads((R/'validation/shared_kinematics.json').read_text())['passed']
    step('initial_validation','validate24.py')
    assert json.loads((R/'validation/initial_field.json').read_text())['passed']
    step('certify','certify24.py')
    step('optimization','optimize_outer6.py','--optimize')
    assert (R/'best_feasible.json').exists(),'No feasible candidate saved'
    for name in ('cold','p5','outer'):step('final_'+name,'validate_final.py',name)
    step('export','export_final_fields.py')
    record.update(numerical_pipeline_complete=True,visual_QA_pending=True)
except BaseException:
    record.update(numerical_pipeline_complete=False,error=traceback.format_exc());raise
finally:
    record.update(end_utc=utc(),wall_s=time.monotonic()-start)
    save(R/'pipeline_summary.json',record);save(R/'status_pipeline.json',record)
    (R/'pipeline.lock').unlink()
    (R/'telemetry.stop').write_text(utc())
