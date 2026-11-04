
from pathlib import Path
from datetime import datetime,timezone
import json,subprocess,time,os,traceback
R=Path(__file__).resolve().parents[1];P=R.parents[1];D=P/'outer5_lower1_depth104_z40_a100_recovery_design';A=P/'artifacts/axis_depth104_z40_a100_20261103_v2';stages=[]
def save(p,v):p.write_text(json.dumps(v,indent=2))
def run(label,script,args=()):
 t=time.monotonic();start=datetime.now(timezone.utc).isoformat()
 with (R/'logs'/('recovery_'+label+'.log')).open('x') as log:
  q=subprocess.run(['bash',str(R/'linux_python.sh'),str(script),*args],cwd=R,stdout=log,stderr=subprocess.STDOUT)
 row=dict(stage=label,start_utc=start,end_utc=datetime.now(timezone.utc).isoformat(),wall_s=time.monotonic()-t,returncode=q.returncode)
 stages.append(row);save(R/'recovery_timing.json',stages);print(json.dumps(row),flush=True);return q.returncode
rc=run('optimize',R/'code/observed_search.py')
if rc:
 # Preserve only previously converged feasible candidates; do not accept a failed field.
 best=json.loads((R/'results/best_feasible.json').read_text());assert best['nonlinear_residual']<1e-12 and best['mean_mT']>=28 and best['minimum_gap_mm']>=.5-1e-8
 history=json.loads((R/'results/history.json').read_text()) if (R/'results/history.json').exists() else []
 failure=json.loads((R/'results/failure.json').read_text())
 result=dict(initial=json.loads((R/'baseline/fit_result.json').read_text()),selected=best,iterations=len(history),elapsed_s=stages[-1]['wall_s'],termination=dict(reason=failure['error'],optimizer_success=False,strict_KKT_certified=False,optimization_ended_with_error=True))
 save(R/'results/selected_candidate.json',best);save(R/'results/optimization_result.json',result)
for label,script,args in [
 ('independent',D/'finalize.py',('--name',R.name)),
 ('geometry',D/'audit_final_geometry.py',()),
 ('surface',D/'export_surface.py',()),
 ('3d',D/'render_geometry.py',('--name',R.name)),
 ('slit',D/'render_slit_detail.py',()),
 ('lower',D/'render_lower_row.py',()),
 ('global_field',D/'render_global_field.py',()),
 ('runtime',D/'audit_all_runtime.py',()),
 ('axis',A/'evaluate_axis.py',()),
 ('axis_features',A/'axis_features.py',()),
 ('axis_plot',A/'make_deliverables.py',())]:
 if run(label,script,args):raise SystemExit(1)
(R/'postprocessing.end').write_text(datetime.now(timezone.utc).isoformat())
save(R/'validation/recovery_numerics_complete.json',dict(complete=True,prior_major_iterations=12,optimization_converged=json.loads((R/'results/optimization_result.json').read_text())['termination']['optimizer_success'],remote_jobs_complete=True,local_QA_report_pending=True))
