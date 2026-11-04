"""Finish only evidence audits and saved-field figures after a named-path reporting error."""
import json,subprocess,time,traceback
from pathlib import Path
from datetime import datetime,timezone
D=Path(__file__).resolve().parent;P=D.parent
R=P/'runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1'
read=lambda p:json.loads(p.read_text())
utc=lambda:datetime.now(timezone.utc).isoformat()
def save(p,q):p.write_text(json.dumps(q,indent=2)+'\n')
assert read(R/'independent_checks/results.json')['accepted']
assert read(R/'validation/final_slit_geometry.json')['passed']
assert (R/'validation/pipeline.end').exists() and not (R/'validation/postprocessing_recovery.begin').exists()
(R/'validation/postprocessing_recovery.begin').write_text(utc());start=time.monotonic();stages=[]
try:
    for label,script,args in [('guard','audit_numerical_guard.py',[]),('runtime','audit_all_runtime.py',[]),('surface','export_surface.py',[]),('geometry_plot','render_geometry.py',['--name',R.name]),('slit_plot','render_slit_detail.py',[]),('lower_plot','render_lower_row.py',[]),('global_field','render_global_field.py',[])]:
        row=dict(stage=label,started_utc=utc(),state='running');stages.append(row);t=time.monotonic()
        save(R/'logs/pipeline_stage.json',row)
        with (R/'logs'/(label+'_postprocessing_recovery.log')).open('x') as f:
            p=subprocess.run(['bash',str(R/'linux_python.sh'),str(D/script),*args],cwd=R,stdout=f,stderr=subprocess.STDOUT)
        row.update(returncode=p.returncode,state='passed' if p.returncode==0 else 'failed',finished_utc=utc(),wall_s=time.monotonic()-t)
        save(R/'postprocessing_recovery_timing.json',stages);print(json.dumps(row),flush=True)
        assert p.returncode==0,label+' failed'
    assert read(R/'validation/numerical_guard_audit.json')['passed']
    assert read(R/'validation/gpu_all_execution_metadata.json')['passed']
    finished=utc();started=(R/'validation/pipeline.begin').read_text().strip()
    save(R/'validation/remote_pipeline_complete.json',dict(complete=True,started_utc=started,finished_utc=finished,wall_s=(datetime.fromisoformat(finished)-datetime.fromisoformat(started)).total_seconds(),stages=read(R/'pipeline_timing.json')+stages,recovery_wall_s=time.monotonic()-start,recovery_did_not_repeat_numerical_solves=True,prior_error='guard audit referenced old process-receipt filename; exact failure retained in validation/pipeline_failure.json',GPU_coverage_scope='Initial field through all optimization and independent verification; later audit/figure-only recovery excluded.',Deer_retrieval_and_visual_QA_pending=True))
except BaseException:
    save(R/'validation/postprocessing_recovery_failure.json',dict(utc=utc(),error=traceback.format_exc()));raise
finally:
    (R/'validation/postprocessing_recovery.end').write_text(utc())
    save(R/'logs/pipeline_stage.json',dict(stage='postprocessing_recovery_finished',utc=utc()))
