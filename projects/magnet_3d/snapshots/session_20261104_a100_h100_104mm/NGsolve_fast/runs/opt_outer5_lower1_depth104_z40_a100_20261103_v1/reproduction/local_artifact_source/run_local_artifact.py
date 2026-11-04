"""Timed local artifact stages after verified retrieval; no numerical solver."""
import argparse,json,os,subprocess,time
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v1';O=R/'output';D=Path(__file__).resolve().parent;A=P/'artifacts/axis_depth104_z40_a100_20261103_v1'
p=argparse.ArgumentParser();p.add_argument('stage',choices=['axis_plot','performance','report','render_pdf']);p.add_argument('--attempt',type=int,default=1);a=p.parse_args()
py='C:/Users/shiro/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
plot_py='C:/dev/ngsolve_femm_compare/.venv/Scripts/python.exe'
commands={'axis_plot':[plot_py,'-B',str(A/'make_deliverables.py')],'performance':[plot_py,'-B',str(D/'summarize_performance.py')],'report':[py,'-B',str(D/'build_report.py')]}
if a.stage=='render_pdf':
 target=O/'pdf'/f'qa_render_{a.attempt}';target.mkdir(exist_ok=False)
 commands['render_pdf']=['C:/Users/shiro/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/poppler/Library/bin/pdftoppm.exe','-png','-r','100',str(O/'pdf/magnet_optimization_depth104_ROI40_A100_report.pdf'),str(target/'page')]
row={'stage':a.stage,'attempt':a.attempt,'started_utc':datetime.now(timezone.utc).isoformat()};t=time.monotonic();log=O/f'local_{a.stage}_{a.attempt}.log'
with log.open('x',encoding='utf8') as f:
 rc=subprocess.run(commands[a.stage],cwd=P,stdout=f,stderr=subprocess.STDOUT,env={**os.environ,'PYTHONIOENCODING':'utf-8','PYTHONDONTWRITEBYTECODE':'1','MPLCONFIGDIR':str(O/'matplotlib_config')}).returncode
row.update(finished_utc=datetime.now(timezone.utc).isoformat(),wall_s=time.monotonic()-t,returncode=rc)
with (O/'local_artifact_timing.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(row)+'\n')
print(json.dumps(row))
if rc:print(log.read_text(encoding='utf8')[-5000:])
raise SystemExit(rc)
