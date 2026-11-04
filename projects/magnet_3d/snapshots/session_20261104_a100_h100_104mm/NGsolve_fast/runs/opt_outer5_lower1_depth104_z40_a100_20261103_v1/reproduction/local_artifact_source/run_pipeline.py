"""Sequential Linux execution; every measured phase uses the same host clock."""
import argparse,json,os,subprocess,sys,time,traceback
from datetime import datetime,timezone
from pathlib import Path
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent;N='opt_outer5_lower1_depth104_z40_a100_20261103_v1';R=P/'runs'/N
p=argparse.ArgumentParser();p.add_argument('--from-stage',default='initial');p.add_argument('--through-stage');a=p.parse_args()
utc=lambda:datetime.now(timezone.utc).isoformat()
read=lambda p:json.loads(p.read_text())
def write(p,v):
 temp=p.with_suffix('.tmp');temp.write_text(json.dumps(v,indent=2)+'\n');os.replace(temp,p)
clockpath=R/'task_timing.json'
if not clockpath.exists():write(clockpath,{'started_utc':utc(),'time_basis':'remote Linux monotonic wall time; excludes prior Deer preparation and transfer, separately recorded','stages':[]})
def stage(label,script,extra=()):
 clock=read(clockpath);attempt=1+sum(q['stage']==label for q in clock['stages'])
 log=R/'condition_logs'/f'{label}_attempt{attempt}.log'
 row={'stage':label,'attempt':attempt,'started_utc':utc(),'status':'running','log':str(log)}
 write(R/'condition_stage.json',row);print(json.dumps(row),flush=True);start=time.monotonic()
 with log.open('x') as f:r=subprocess.run([sys.executable,'-u','-B',D/script,*extra],cwd=R,stdout=f,stderr=subprocess.STDOUT)
 row.update(finished_utc=utc(),wall_s=time.monotonic()-start,exit_code=r.returncode,status='completed' if r.returncode==0 else 'failed')
 clock=read(clockpath);clock['stages'].append(row);write(clockpath,clock);write(R/'condition_stage.json',row);print(json.dumps(row),flush=True)
 return r.returncode
stages=[('initial','run_study.py',('--name',N,'--stage','initial')),('baseline','run_study.py',('--name',N,'--stage','baseline')),('gradient','validate_gradient.py',('--name',N)),('runtime_audit','audit_runtime.py',()),('optimize','run_study.py',('--name',N,'--stage','optimize')),('independent_and_field_plots','finalize.py',('--name',N))]
labels=[q[0] for q in stages];assert a.from_stage in labels
for label,script,extra in stages[labels.index(a.from_stage):]:
 rc=stage(label,script,extra)
 if rc:raise SystemExit(rc)
 if label==a.through_stage:raise SystemExit(0)
clock=read(clockpath);clock.update(numerics_finished_utc=utc(),numerics_wall_s=sum(s['wall_s'] for s in clock['stages']));write(clockpath,clock)
write(R/'condition_stage.json',{'stage':'numerics_complete','status':'awaiting_geometry_QA_report','utc':utc()})
