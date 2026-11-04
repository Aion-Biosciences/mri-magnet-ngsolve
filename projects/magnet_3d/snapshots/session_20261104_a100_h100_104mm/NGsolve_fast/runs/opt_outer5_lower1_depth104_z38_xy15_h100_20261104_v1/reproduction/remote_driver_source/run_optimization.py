"""Validated optimization then independent verification; failure candidates excluded."""
import json,subprocess,time,traceback
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1];D=Path(__file__).resolve().parent;N='opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v1';R=P/'runs'/N
read=lambda p:json.loads(p.read_text())
def utc():return datetime.now(timezone.utc).isoformat()
def save(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
assert read(R/'validation/preflight_complete.json')['passed']
assert read(R/'validation/gpu_preflight.json')['passed'] and read(R/'validation/initial_gradient_validation.json')['passed']
stages=[];beg=utc()
def run(label,args):
 t=time.monotonic();row=dict(stage=label,started_utc=utc(),state='running');stages.append(row);save(R/'study_timing.json',stages)
 with (R/'logs'/(label+'_driver.log')).open('x') as log:
  q=subprocess.run(['bash',str(R/'linux_python.sh'),*map(str,args)],cwd=R,stdout=log,stderr=subprocess.STDOUT)
 row.update(state='passed' if q.returncode==0 else 'failed',returncode=q.returncode,finished_utc=utc(),wall_s=time.monotonic()-t);save(R/'study_timing.json',stages);print(json.dumps(row),flush=True)
 return q.returncode
try:
 rc=run('optimization',[D/'run_study.py','--name',N,'--stage','optimize'])
 if rc:
  best=read(R/'results/best_feasible.json')
  assert best['nonlinear_residual']<1e-12 and best['mean_mT']>=28. and best['minimum_gap_mm']>=.5-1e-8
  h=read(R/'results/history.json') if (R/'results/history.json').exists() else []
  failed=[p for p in sorted((R/'evaluations').iterdir()) if not (p/'fit_result.json').exists()]
  reason=dict(reason='Numerical/implementation failure during optimization; inspect preserved optimization_driver.log and stage_optimize.failure.json',optimizer_success=False,strict_KKT_certified=False,optimization_ended_with_error=True,failed_candidate=failed[-1].name if failed else None)
  save(R/'results/selected_candidate.json',best)
  save(R/'results/optimization_result.json',dict(initial=read(R/'baseline/fit_result.json'),selected=best,termination=reason,iterations=h[-1]['iteration'] if h else 0,unique_FEM_evaluations=len(list((R/'evaluations').iterdir())),elapsed_s=stages[-1]['wall_s'],scope='Verified feasible candidate retained after failure; no optimality convergence claimed'))
 if run('independent_validation_and_ROI_plots',[D/'finalize.py','--name',N]):raise RuntimeError('Final independent validation/plots failed; preserve all results')
 assert read(R/'independent_checks/results.json')['accepted']
 save(R/'validation/numerics_complete.json',dict(complete=True,started_utc=beg,finished_utc=utc(),optimization_converged=read(R/'results/optimization_result.json')['termination']['optimizer_success'],independent_checks_passed=True,local_retrieval_and_QA_pending=True))
except BaseException:
 save(R/'validation/optimization_pipeline_failure.json',dict(utc=utc(),error=traceback.format_exc()));raise
