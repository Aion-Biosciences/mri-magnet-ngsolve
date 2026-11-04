"""Sequential local saved-field auditing and figures, after verified retrieval."""
import json,os,subprocess,time,traceback
from datetime import datetime,timezone
from pathlib import Path
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent
N='opt_outer5_lower1_depth104_z36_a100_20261103_v2';R=P/'runs'/N;O=R/'output'
A=P/'artifacts/lambda104_z36_20261103_continuation';AX=P/'artifacts/axis_depth104_z36_a100_20261103_v2'
PY=Path('C:/dev/ngsolve_femm_compare/.venv/Scripts/python.exe')
read=lambda p:json.loads(p.read_text(encoding='utf8'))
assert read(A/'retrieval_receipt.json')['verified']
assert read(R/'independent_checks/results.json')['accepted']
assert read(R/'validation/numerics_complete.json')['complete']
env=os.environ.copy()
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):env[k]='1'
cache=R/'cache/local_figures';cache.mkdir(parents=True,exist_ok=True)
env['MPLCONFIGDIR']=str(cache/'matplotlib');env['XDG_CACHE_HOME']=str(cache)
timing=O/'local_artifact_timing.jsonl'
done={q['stage'] for s in timing.read_text().splitlines() if (q:=json.loads(s))['state']=='passed'} if timing.exists() else set()
steps=[('termination_audit',[D/'audit_termination.py']),('failed_mesh_diagnostic',[D/'diagnose_failed_mesh.py']),('geometry_audit',[D/'audit_final_geometry.py']),('runtime_audit',[D/'audit_all_runtime.py']),('symmetry_audit',[D/'audit_numerical_guard.py']),
 ('surface_final',[D/'export_surface.py']),('geometry_final',[D/'render_geometry.py','--name',N]),('slit_final',[D/'render_slit_detail.py']),
 ('lower_row',[D/'render_lower_row.py']),('global_field',[D/'render_global_field.py']),
 ('axis_evaluate',[AX/'evaluate_axis.py']),('axis_features',[AX/'axis_features.py']),('axis_plot',[AX/'make_deliverables.py'])]
for label,args in steps:
 if label in done:continue
 stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S');t=time.monotonic()
 row=dict(stage=label,started_utc=datetime.now(timezone.utc).isoformat())
 with (R/'logs'/('local_'+label+'_'+stamp+'.log')).open('x',encoding='utf8') as log:
  q=subprocess.run([str(PY),'-B',*map(str,args)],cwd=P,env=env,stdout=log,stderr=subprocess.STDOUT)
 row.update(state='passed' if q.returncode==0 else 'failed',returncode=q.returncode,wall_s=time.monotonic()-t,finished_utc=datetime.now(timezone.utc).isoformat())
 with timing.open('a',encoding='utf8') as f:f.write(json.dumps(row)+'\n')
 print(json.dumps(row),flush=True)
 if q.returncode:raise RuntimeError('Local stage failed: '+label)
subprocess.run([str(PY),'-B',str(D/'summarize_performance.py')],cwd=P,env=env,check=True)
print(json.dumps(dict(saved_field_figures_complete=True,visual_QA_and_PDF_pending=True)),flush=True)
