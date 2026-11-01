"""Stop only this run's verification pipeline after a proven geometry defect."""
import json,os,signal,time
from pathlib import Path
from datetime import datetime,timezone
import psutil
name='opt_outer3_depth62_z36_20261101_v1'
R=Path(__file__).resolve().parents[1]/'runs'/name
assert not json.loads((R/'validation/yoke_symmetry_audit.json').read_text())['left_right_symmetry_passed']
parents=[]
for p in psutil.process_iter(['pid','cmdline']):
 cmd=p.info['cmdline'] or []
 if name in cmd and any(s.endswith('/execute_condition.py') for s in cmd):parents.append(p)
assert len(parents)<=1
records=[]
for root in parents:
 targets=root.children(recursive=True)+[root]
 for p in targets:
  cmd=p.cmdline();assert name in cmd,(p.pid,cmd)
  records.append(dict(pid=p.pid,cmdline=cmd))
 for p in targets:p.terminate()
 gone,alive=psutil.wait_procs(targets,timeout=10)
 for p in alive:p.kill()
 gone2,alive=psutil.wait_procs(alive,timeout=5)
 assert not alive
out=dict(utc=datetime.now(timezone.utc).isoformat(),reason='Saved geometric boundary is not left-right mirror symmetric in unequal-angle yoke gap connections; candidate invalid for requested model.',stopped_only_this_run=True,processes=records,adopted_candidate=False,needs_corrected_new_run=True)
(R/'validation/invalid_geometry_disposition.json').write_text(json.dumps(out,indent=2)+'\n')
(R/'condition_stage.json').write_text(json.dumps(dict(stage='invalid_geometry_attempt_preserved',status='stopped',**out),indent=2)+'\n')
print(json.dumps(out))
