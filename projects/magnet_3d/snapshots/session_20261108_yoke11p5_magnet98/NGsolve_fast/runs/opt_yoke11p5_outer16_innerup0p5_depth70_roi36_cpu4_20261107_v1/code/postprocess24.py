"""Local artifact generation after verified numerical completion; never solves.
Human visual inspection remains explicitly pending and is not certified here.
"""
from pathlib import Path
import datetime,json,subprocess,sys,time,traceback
R=Path(__file__).resolve().parents[1]
utc=lambda:datetime.datetime.now(datetime.timezone.utc).isoformat()
out=R/'postprocess_status.json'
def save(d):out.write_text(json.dumps(d,indent=2)+'\n')
with (R/'postprocess.lock').open('x') as f:f.write(str(__import__('os').getpid()))
record=dict(start_utc=utc(),new_FEM_solves=0,visual_QA_pending=True,steps=[])
try:
    save(dict(record,stage='waiting_for_existing_numerical_pipeline'))
    while (R/'pipeline.lock').exists():time.sleep(15)
    p=json.loads((R/'pipeline_summary.json').read_text())
    assert p.get('numerical_pipeline_complete'), 'Numerical verification incomplete; no final artifacts certified'
    # Numerical pipeline stops telemetry; wait for its final metadata flush.
    for _ in range(10):
        if (R/'logs/GPU_usage_metadata.json').exists():break
        time.sleep(1)
    for name in ('plot24.py','report24.py','report_pdf24.py'):
        row=dict(script=name,start_utc=utc());save(dict(record,stage=name))
        with (R/'logs'/('postprocess_'+name+'.log')).open('x') as log:
            rc=subprocess.call([sys.executable,'-u','-B',str(R/'code'/name)],cwd=R,stdout=log,stderr=subprocess.STDOUT)
        row.update(returncode=rc,end_utc=utc());record['steps'].append(row)
        assert rc==0,(name,rc)
    record.update(artifact_generation_complete=True,stage='awaiting_human_visual_QA')
except BaseException:
    record.update(artifact_generation_complete=False,stage='stopped',error=traceback.format_exc());raise
finally:
    record['end_utc']=utc();save(record);(R/'postprocess.lock').unlink()
