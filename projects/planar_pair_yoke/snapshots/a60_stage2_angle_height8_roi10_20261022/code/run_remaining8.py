"""Sequential stages, with STOP checked before any further expensive work."""
import os,sys,json,subprocess,time,traceback
from telemetry import ROOT,atomic_json,status,emit,utc
from stop_control import check_stop

def main():
    release=json.loads((ROOT/'validation/optimization_release.json').read_text());assert release['released'];check_stop()
    phases=[('optimization','optimize8.py','results/optimization_result.json'),('final_validation','final_validate8.py','results/final_summary.json'),('figures','draw8.py','results/figure_metadata.json')]
    for name,script,completion in phases:
        check_stop()
        if (ROOT/completion).exists():
            if name=='optimization':
                result=json.loads((ROOT/completion).read_text());assert not result['stop_reason'].startswith('ERROR:')
            emit('completed_stage_reused',stage=name,completion=completion);continue
        status(stage='pipeline_'+name,active=True);emit('pipeline_stage_start',stage=name,script=script)
        subprocess.run([sys.executable,'-B','-u','-X','utf8',str(ROOT/'code'/script)],cwd=ROOT,check=True)
        check_stop()
    status(stage='finished_numerics_and_figures_pending_visual_review',active=False);emit('pipeline_finished_pending_visual_review')
if __name__=='__main__':
    lock=ROOT/'pipeline.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,json.dumps(dict(pid=os.getpid(),utc=utc())).encode());os.close(fd)
    try:main()
    except BaseException as ex:
        (ROOT/'logs'/('pipeline8_failure_'+str(time.time_ns())+'.log')).write_text(traceback.format_exc(),encoding='utf-8');status(stage='pipeline_stopped',active=False,error=str(ex));raise
    finally:lock.unlink()
