"""Single sequential initial-field/accuracy/sensitivity pipeline, no optimization."""
import json,subprocess,time,sys,traceback
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1];D=Path(__file__).resolve().parent;N='opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1';R=P/'runs'/N
def utc():return datetime.now(timezone.utc).isoformat()
def save(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
stages=[];start=time.monotonic()
steps=[('initial',[D/'run_study.py','--name',N,'--stage','initial']),('baseline',[D/'run_study.py','--name',N,'--stage','baseline']),('accuracy',[D/'initial_accuracy.py']),('sensitivity',[D/'initial_sensitivity.py'])]
try:
 for label,args in steps:
  t=time.monotonic();row=dict(stage=label,started_utc=utc(),state='running');stages.append(row);save(R/'validation/preflight_timing.json',stages)
  print(json.dumps(row),flush=True)
  with (R/'logs'/('preflight_'+label+'.log')).open('x') as log:
   q=subprocess.run(['bash',str(R/'linux_python.sh'),*map(str,args)],cwd=R,stdout=log,stderr=subprocess.STDOUT)
  row.update(state='passed' if q.returncode==0 else 'failed',returncode=q.returncode,finished_utc=utc(),wall_s=time.monotonic()-t);save(R/'validation/preflight_timing.json',stages);print(json.dumps(row),flush=True)
  if q.returncode:raise RuntimeError('Preflight failed: '+label)
 save(R/'validation/preflight_complete.json',dict(passed=True,utc=utc(),wall_s=time.monotonic()-start,stages=stages,optimization_launched=False))
except BaseException:
 save(R/'validation/preflight_failure.json',dict(utc=utc(),error=traceback.format_exc(),wall_s=time.monotonic()-start));raise
