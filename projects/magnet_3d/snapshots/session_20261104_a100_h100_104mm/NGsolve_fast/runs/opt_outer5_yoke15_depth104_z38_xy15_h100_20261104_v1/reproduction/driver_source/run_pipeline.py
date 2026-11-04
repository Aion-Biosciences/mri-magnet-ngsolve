"""New-geometry preflight gates optimization; one worker and complete GPU telemetry."""
import json,subprocess,time,traceback
from pathlib import Path
from gpu_telemetry import Recorder,utc
D=Path(__file__).resolve().parent;P=D.parent;N='opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1';R=P/'runs'/N
read=lambda p:json.loads(p.read_text())
def save(p,v):
 tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(v,indent=2)+'\n');tmp.replace(p)
assert read(R/'validation/proposal_geometry_proposal.json')['passed']
assert not (R/'validation/pipeline.begin').exists()
(R/'validation/pipeline.begin').write_text(utc());begin=utc();start=time.monotonic();recorder=Recorder(R);stages=[]
def run(label,script,*args):
 recorder.check();row=dict(stage=label,started_utc=utc(),state='running');stages.append(row)
 save(R/'logs/pipeline_stage.json',row);save(R/'pipeline_timing.json',stages);t=time.monotonic()
 with (R/'logs'/(label+'_pipeline.log')).open('x') as f:
  q=subprocess.run(['bash',str(R/'linux_python.sh'),str(D/script),*args],cwd=R,stdout=f,stderr=subprocess.STDOUT)
 row.update(state='passed' if q.returncode==0 else 'failed',finished_utc=utc(),wall_s=time.monotonic()-t,returncode=q.returncode)
 save(R/'pipeline_timing.json',stages);print(json.dumps(row),flush=True)
 assert q.returncode==0,'Failed '+label+'; no dependent stage released'
try:
 run('preflight','run_preflight.py')
 s=read(R/'config/experiment.json');assert s['max_accepted_iterations']==30
 s['solver_execution_blocked_pending_geometry_validation']=False;s['run_stage']='preflight_passed_optimization';save(R/'config/experiment.json',s)
 run('optimization_and_independent_checks','run_optimization.py')
 assert read(R/'results/optimization_result.json')['iterations']<=30
 for label,script in [('geometry','audit_final_geometry.py'),('guard','audit_numerical_guard.py'),('runtime','audit_all_runtime.py'),('surface','export_surface.py'),('geometry_plot','render_geometry.py'),('slit_plot','render_slit_detail.py'),('lower_plot','render_lower_row.py'),('global_field','render_global_field.py')]:
  run(label,script,*(['--name',N] if label=='geometry_plot' else []))
 save(R/'validation/remote_pipeline_complete.json',dict(complete=True,started_utc=begin,finished_utc=utc(),wall_s=time.monotonic()-start,stages=stages,Deer_retrieval_and_visual_QA_pending=True))
except BaseException:
 save(R/'validation/pipeline_failure.json',dict(utc=utc(),error=traceback.format_exc(),wall_s=time.monotonic()-start));raise
finally:
 save(R/'logs/pipeline_stage.json',dict(stage='pipeline_finished',utc=utc()));time.sleep(1.1)
 print(json.dumps(dict(telemetry=recorder.close())),flush=True);(R/'validation/pipeline.end').write_text(utc())
