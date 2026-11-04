
from pathlib import Path
import subprocess,json,time,traceback
from datetime import datetime,timezone
R=Path(__file__).resolve().parents[1];stages=json.loads((R/'validation/preflight_stages.json').read_text())
for name in ('recovery_cold.py','recovery_sensitivity.py'):
 t=time.monotonic();beg=datetime.now(timezone.utc).isoformat()
 with (R/'logs'/('preflight_retry_'+name+'.log')).open('x') as log:
  q=subprocess.run(['bash',str(R/'linux_python.sh'),str(R/'code'/name)],cwd=R,stdout=log,stderr=subprocess.STDOUT)
 row=dict(stage=name,start_utc=beg,end_utc=datetime.now(timezone.utc).isoformat(),wall_s=time.monotonic()-t,returncode=q.returncode)
 stages.append(row);(R/'validation/preflight_stages.json').write_text(json.dumps(stages,indent=2));print(json.dumps(row),flush=True)
 if q.returncode:raise SystemExit(q.returncode)
(R/'validation/recovery_preflight_complete.json').write_text(json.dumps(dict(passed=True,stages=stages),indent=2))
