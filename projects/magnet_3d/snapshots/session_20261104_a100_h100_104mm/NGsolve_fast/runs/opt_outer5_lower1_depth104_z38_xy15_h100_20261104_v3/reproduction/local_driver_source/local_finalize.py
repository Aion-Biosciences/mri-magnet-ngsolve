"""Local audits and plotting from recovered files; no new field solve."""
import ast,json,os,shutil,subprocess,time,hashlib
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1];D=Path(__file__).resolve().parent;N='opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v3';R=P/'runs'/N
OLD=P/'runs/opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v1';A=P/'artifacts/h100_roi38_continue5_20261104'
assert json.loads((A/'retrieval_receipt.json').read_text())['verified']
for p in D.glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
src=OLD/'source/previous_full_angle_bounds_geometry.json';dst=R/'source'/src.name
if dst.exists():assert dst.read_bytes()==src.read_bytes()
else:shutil.copy2(src,dst)
(R/'source/reused_angle_bounds_evidence.json').write_text(json.dumps(dict(source=str(src),sha256=hashlib.sha256(src.read_bytes()).hexdigest(),same_geometry_kernel_and_angle_bounds=True),indent=2)+'\n')
env=dict(os.environ);env.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',PYTHONIOENCODING='utf-8',MPLCONFIGDIR=str(R/'cache/local_plots/matplotlib'))
PY=Path(r'C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe');stages=[]
for label,args in [
 ('geometry_audit',['audit_final_geometry.py']),('runtime_audit',['audit_all_runtime.py']),('symmetry_audit',['audit_numerical_guard.py']),
 ('surface',['export_surface.py']),('geometry_3d',['render_geometry.py','--name',N]),
 ('slit_detail',['render_slit_detail.py']),('gpu_timeline',['analyze_gpu.py']),('summary',['summarize_continuation.py'])]:
 start=time.monotonic();row=dict(stage=label,started_utc=datetime.now(timezone.utc).isoformat())
 with (R/'logs'/('local_'+label+'.log')).open('x',encoding='utf8') as log:q=subprocess.run([str(PY),'-B',str(D/args[0]),*args[1:]],env=env,cwd=P,stdout=log,stderr=subprocess.STDOUT)
 row.update(returncode=q.returncode,wall_s=time.monotonic()-start,finished_utc=datetime.now(timezone.utc).isoformat());stages.append(row)
 (R/'local_finalization_timing.json').write_text(json.dumps(stages,indent=2)+'\n');print(json.dumps(row),flush=True)
 if q.returncode:raise RuntimeError('Local postprocessing failed; preserve log: '+label)
