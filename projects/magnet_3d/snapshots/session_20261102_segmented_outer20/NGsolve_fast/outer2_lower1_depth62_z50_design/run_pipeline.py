"""Sequential authorized local study with Windows-host wall times and logs."""
import argparse,json,subprocess,sys,time
from datetime import datetime,timezone
from pathlib import Path
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent;NAME='opt_outer2_lower1_depth62_z50_20261102_v1';R=P/'runs'/NAME
p=argparse.ArgumentParser();p.add_argument('--from-stage',default='static');p.add_argument('--through-stage');a=p.parse_args()
utc=lambda:datetime.now(timezone.utc).isoformat()
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def write(p,v):p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
def linux(path):return '/mnt/c/'+path.relative_to(Path('C:/')).as_posix()
logs=R/'condition_logs';logs.mkdir(exist_ok=True)
def stage(label,script,extra=(),windows=False):
 timing=read(R/'task_timing.json');attempt=1+sum(q['stage']==label for q in timing['stages'])
 log=logs/(label+('' if attempt==1 else '_attempt'+str(attempt))+'.log')
 cmd=([sys.executable,'-u','-B',str(D/script)] if windows else
      ['wsl.exe','-d','Ubuntu-24.04','--','bash',linux(R/'linux_python.sh'),linux(D/script)])+list(extra)
 record=dict(stage=label,attempt=attempt,started_utc=utc(),status='running',log=str(log))
 write(R/'condition_stage.json',record);print(json.dumps(record),flush=True);start=time.perf_counter()
 with log.open('x',encoding='utf8') as f:ret=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT)
 record.update(finished_utc=utc(),wall_s=time.perf_counter()-start,exit_code=ret.returncode,status='completed' if ret.returncode==0 else 'failed')
 timing=read(R/'task_timing.json');timing['stages'].append(record);write(R/'task_timing.json',timing)
 write(R/'condition_stage.json',record);print(json.dumps(record),flush=True)
 return ret.returncode
stages=[('static','validate_static.py',(),True),('geometry','validate_geometry.py',(),False),
 ('initial','run_study.py',('--name',NAME,'--stage','initial'),False),
 ('baseline','run_study.py',('--name',NAME,'--stage','baseline'),False),
 ('gradient','validate_gradient.py',('--name',NAME),False),
 ('optimize','run_study.py',('--name',NAME,'--stage','optimize'),False),
 ('independent_and_field_plots','finalize.py',('--name',NAME),False),
 ('final_geometry','audit_final_geometry.py',(),False),('contacts','verify_contact_faces.py',(),False),
 ('surface','export_surface.py',(),False),('render_3d','render_geometry.py',('--name',NAME),False),
 ('render_detail','render_slit_detail.py',(),False),('render_final_detail','render_final_detail.py',(),True),
 ('render_lower_row','render_lower_row.py',(),True),('host_audit','report_run.py',('--name',NAME),True),
 ('job_completion','check_job_completion.py',('--name',NAME),False)]
labels=[q[0] for q in stages];assert a.from_stage in labels
for label,script,extra,windows in stages[labels.index(a.from_stage):]:
 rc=stage(label,script,extra,windows)
 if rc:
  if label=='optimize' and (R/'validation/stage_optimize.failure.json').exists() and 'cuDSS requires numerically symmetric values' in read(R/'validation/stage_optimize.failure.json')['traceback']:
   for lab,scr in [('seal_best','seal_best_after_failure.py'),('guard_diagnosis','diagnose_saved_matrix.py')]:
    if stage(lab,scr,('--name',NAME),True):sys.exit(1)
  else:sys.exit(rc)
 if label==a.through_stage:sys.exit(0)
write(R/'condition_stage.json',dict(stage='numerics_and_figures_complete',status='awaiting_visual_QA_and_host_report',utc=utc()))
print(json.dumps(dict(stage='numerics_and_figures_complete',new_optimization_retries=0)),flush=True)
