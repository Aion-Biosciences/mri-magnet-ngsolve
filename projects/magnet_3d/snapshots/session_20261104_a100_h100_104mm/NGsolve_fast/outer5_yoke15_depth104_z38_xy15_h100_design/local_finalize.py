"""Local postprocessing after exact recovery; saved-field evaluation only."""
import ast,hashlib,json,os,shutil,subprocess,time
from datetime import datetime,timezone
from pathlib import Path
P=Path(__file__).resolve().parents[1];D=Path(__file__).resolve().parent;R=P/'runs/opt_outer5_yoke15_depth104_z38_xy15_h100_20261104_v1';A=P/'artifacts/h100_yoke15_roi38_20261104';AX=P/'artifacts/axis_yoke15_depth104_z38_xy15_h100_20261104_v1'
assert json.loads((A/'retrieval_receipt.json').read_text())['verified']
env=dict(os.environ);env.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',PYTHONIOENCODING='utf-8',MPLCONFIGDIR=str(R/'cache/local_plots/matplotlib'))
PY=Path(r'C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe');stages=[]
for label,script in [('gpu_timeline',D/'analyze_gpu.py'),('axis_evaluation',AX/'evaluate_axis.py'),('axis_features',AX/'axis_features.py'),('axis_graph',AX/'make_deliverables.py'),('summary',D/'summarize.py'),('comparison_graph',D/'plot_comparison.py')]:
 ast.parse(script.read_text(encoding='utf8'));start=time.monotonic();row=dict(stage=label,started_utc=datetime.now(timezone.utc).isoformat())
 with (R/'logs'/('local_'+label+'.log')).open('x',encoding='utf8') as log:q=subprocess.run([str(PY),'-B',str(script)],env=env,cwd=P,stdout=log,stderr=subprocess.STDOUT)
 row.update(returncode=q.returncode,wall_s=time.monotonic()-start,finished_utc=datetime.now(timezone.utc).isoformat());stages.append(row)
 (R/'local_finalization_timing.json').write_text(json.dumps(stages,indent=2)+'\n');print(json.dumps(row),flush=True)
 if q.returncode:raise RuntimeError('Local postprocessing failed: '+label)
for name in ('center_axis_field_gradient.png','center_axis_field_gradient.csv','stationary_candidates.csv','method_and_source.json'):
 shutil.copy2(AX/name,R/'output'/name)
dest=R/'reproduction/local_finalization_source';dest.mkdir(parents=True,exist_ok=False)
for p in [*D.glob('*.py'),*AX.glob('*.py')]:shutil.copy2(p,dest/p.name)
manifest=[dict(path=p.relative_to(R).as_posix(),size=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in (R/'output').iterdir() if p.is_file()]
(R/'output/deliverable_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(json.dumps(dict(postprocessing_complete=True,visual_QA_still_required=True)))
