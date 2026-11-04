"""Exactly one additional SLSQP phase capped at five iterations, then independent checks."""
import json,subprocess,time,traceback,hashlib
from pathlib import Path
from gpu_telemetry import Recorder,utc
D=Path(__file__).resolve().parent;P=D.parent;N='opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v3';R=P/'runs'/N
read=lambda p:json.loads(p.read_text())
def save(p,v):
 tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(v,indent=2)+'\n');tmp.replace(p)
assert read(R/'config/experiment.json')['max_accepted_iterations']==5
assert not (R/'validation/continuation.begin').exists()
(R/'validation/continuation.begin').write_text(utc())
stages=[];begin=utc();recorder=Recorder(R)
def run(label,script,*args):
 recorder.check();row=dict(stage=label,started_utc=utc(),state='running');stages.append(row)
 save(R/'logs/pipeline_stage.json',row);save(R/'study_timing.json',stages);start=time.monotonic()
 with (R/'logs'/(label+'_driver.log')).open('x') as f:
  q=subprocess.run(['bash',str(R/'linux_python.sh'),str(D/script),*args],cwd=R,stdout=f,stderr=subprocess.STDOUT)
 row.update(state='passed' if q.returncode==0 else 'failed',finished_utc=utc(),wall_s=time.monotonic()-start,returncode=q.returncode)
 save(R/'study_timing.json',stages);print(json.dumps(row),flush=True);return q.returncode
try:
 rc=run('optimization','run_study.py','--name',N,'--stage','optimize')
 if rc:
  best=read(R/'results/best_feasible.json');assert best['nonlinear_residual']<1e-12 and best['minimum_gap_mm']>=.5-1e-8 and best['mean_mT']>=28
  status=read(R/'status.json');assert status['iteration']<=5
  save(R/'results/selected_candidate.json',best)
  save(R/'results/optimization_result.json',dict(initial=read(R/'baseline/fit_result.json'),selected=best,iterations=status['iteration'],elapsed_s=stages[-1]['wall_s'],termination=dict(reason='Numerical/implementation failure; candidate excluded, see optimization_driver.log',optimizer_success=False,strict_KKT_certified=False,optimization_ended_with_error=True)))
 result=read(R/'results/optimization_result.json');assert result['iterations']<=5
 if run('independent_validation_and_ROI_plots','finalize.py','--name',N):raise RuntimeError('Independent validation failed')
 assert read(R/'independent_checks/results.json')['accepted']
 save(R/'validation/numerics_complete.json',dict(complete=True,started_utc=begin,finished_utc=utc(),independent_checks_passed=True,additional_iterations=result['iterations'],maximum_additional_iterations=5,optimization_converged=result['termination']['optimizer_success']))
except BaseException:
 save(R/'validation/continuation_failure.json',dict(utc=utc(),traceback=traceback.format_exc()));raise
finally:
 save(R/'logs/pipeline_stage.json',dict(stage='numerical_pipeline_finished',utc=utc()))
 time.sleep(1.1)
 coverage=recorder.close();print(json.dumps(dict(telemetry_coverage=coverage)),flush=True)
 (R/'validation/continuation.end').write_text(utc())
