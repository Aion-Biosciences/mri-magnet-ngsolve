"""Read adopted saved fields after numerical completion, then build local report."""
import json,subprocess,sys,time
from datetime import datetime,timezone
from pathlib import Path
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent;R=P/'runs/opt_outer2_lower1_depth62_z40_20261102_v1';A=P/'artifacts/axis_z40_20261102_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,v:p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
utc=lambda:datetime.now(timezone.utc).isoformat()
linux=lambda p:'/mnt/c/'+p.relative_to(Path('C:/')).as_posix()
assert read(R/'output/FINAL_SUMMARY.json')['complete']
assert read(R/'validation/job_completion.json')['all_execution_jobs_finished']
def stage(label,cmd):
 clock=read(R/'task_timing.json');attempt=1+sum(q['stage']==label for q in clock['stages'])
 log=R/'condition_logs'/f'{label}_attempt{attempt}.log'
 row=dict(stage=label,attempt=attempt,started_utc=utc(),status='running',log=str(log))
 write(R/'condition_stage.json',row);print(json.dumps(row),flush=True);start=time.perf_counter()
 with log.open('x',encoding='utf8') as f:rc=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT).returncode
 row.update(finished_utc=utc(),wall_s=time.perf_counter()-start,exit_code=rc,status='completed' if rc==0 else 'failed')
 clock=read(R/'task_timing.json');clock['stages'].append(row);write(R/'task_timing.json',clock);write(R/'condition_stage.json',row);print(json.dumps(row),flush=True)
 if rc:sys.exit(rc)
for label,name in [('axis_evaluation','evaluate_axis.py'),('axis_features','axis_features.py')]:
 stage(label,['wsl.exe','-d','Ubuntu-24.04','--','bash',linux(R/'linux_python.sh'),linux(A/name)])
stage('axis_plot',[sys.executable,'-B',str(A/'make_deliverables.py')])
stage('PDF_report',['C:/Users/shiro/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe','-B',str(D/'build_report.py')])
write(R/'condition_stage.json',dict(stage='local_outputs_created',utc=utc(),status='awaiting_visual_QA_and_Library_save'))
