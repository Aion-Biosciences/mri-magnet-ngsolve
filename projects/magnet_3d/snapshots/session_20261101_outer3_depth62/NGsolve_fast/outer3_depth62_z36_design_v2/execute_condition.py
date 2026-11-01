"""Sequential authorized stages for one condition; stop on any failed stage."""
import argparse,json,subprocess,sys
from pathlib import Path
from datetime import datetime,timezone
p=argparse.ArgumentParser();p.add_argument('--name',required=True);p.add_argument('--from-stage',choices=['initial','baseline','gradient','optimize','independent_and_plots','geometry_image'],default='initial');a=p.parse_args()
P=Path(__file__).resolve().parent;R=P.parent/'runs'/a.name
assert json.loads((R/'validation/geometry_static.json').read_text())['passed']
assert json.loads((R/'validation/geometry_mesh.json').read_text())['passed']
assert json.loads((R/'validation/yoke_symmetry.json').read_text())['passed']
stages=[('initial','run_study.py',['--stage','initial']),('baseline','run_study.py',['--stage','baseline']),
 ('gradient','validate_gradient.py',[]),('optimize','run_study.py',['--stage','optimize']),
 ('independent_and_plots','finalize.py',[]),('geometry_image','render_geometry.py',[])]
stages=stages[[q[0] for q in stages].index(a.from_stage):]
logs=R/'condition_logs';logs.mkdir(exist_ok=True)
def record(v):
 v['utc']=datetime.now(timezone.utc).isoformat();(R/'condition_stage.json').write_text(json.dumps(v,indent=2)+'\n');print(json.dumps(v),flush=True)
for label,script,extra in stages:
 record(dict(stage=label,status='running',run=a.name))
 with (logs/(label+'.log')).open('x') as f:
  ret=subprocess.run([sys.executable,'-u','-B',str(P/script),'--name',a.name,*extra],stdout=f,stderr=subprocess.STDOUT)
 if ret.returncode:
  record(dict(stage=label,status='failed',run=a.name,exit_code=ret.returncode,log=str(logs/(label+'.log'))));sys.exit(ret.returncode)
 record(dict(stage=label,status='completed',run=a.name))
result=json.loads((R/'results/optimization_result.json').read_text());validation=json.loads((R/'independent_checks/results.json').read_text())
assert validation['accepted']
row=validation['checks']['cold']
record(dict(stage='numerical_condition_complete',status='completed',run=a.name,termination=result['termination'],
 metrics={k:row[k] for k in ('mean_mT','total_RMS_ppm','residual_RMS_ppm','gradient_norm_T_m','J','minimum_gap_mm')},
 independent_checks_passed=True,visual_review_pending=True,host_audit_pending=True))
