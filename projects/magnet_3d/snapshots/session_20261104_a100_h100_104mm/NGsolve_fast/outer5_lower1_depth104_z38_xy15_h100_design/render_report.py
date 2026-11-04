"""Build and render every report page; visual acceptance remains a separate human-visible check."""
import argparse,json,os,shutil,subprocess,time
from datetime import datetime,timezone
from pathlib import Path
from pypdf import PdfReader
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent
R=P/'runs/opt_outer5_lower1_depth104_z38_xy15_h100_20261104_v1';O=R/'output'
PY=Path('C:/Users/shiro/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe')
POP=Path('C:/Users/shiro/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/poppler/Library/bin/pdftoppm.exe')
p=argparse.ArgumentParser();p.add_argument('--qa-name',required=True);args=p.parse_args()
assert args.qa_name.replace('_','').isalnum()
qa=O/'pdf'/args.qa_name;qa.mkdir(parents=True,exist_ok=False)
env=os.environ.copy();env.update(PYTHONIOENCODING='utf-8',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
def stage(label,command):
 start=time.monotonic();row=dict(stage=label,started_utc=datetime.now(timezone.utc).isoformat(),render_version=args.qa_name)
 with (qa/(label+'.log')).open('x',encoding='utf8') as log:
  q=subprocess.run(list(map(str,command)),cwd=P,env=env,stdout=log,stderr=subprocess.STDOUT)
 row.update(state='passed' if q.returncode==0 else 'failed',returncode=q.returncode,wall_s=time.monotonic()-start,finished_utc=datetime.now(timezone.utc).isoformat())
 with (O/'local_artifact_timing.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(row)+'\n')
 print(json.dumps(row),flush=True)
 if q.returncode:raise RuntimeError(label+' failed; see '+str(qa))
stage('PDF_build',[PY,'-B',D/'build_report.py'])
pdf=O/'pdf/H100_ROI38_magnet_optimization_report.pdf';shutil.copy2(pdf,qa/'source_report.pdf')
pages=len(PdfReader(pdf).pages)
stage('PDF_render',[POP,'-r','130','-png',pdf,qa/'page'])
images=sorted(qa.glob('page-*.png'));assert len(images)==pages
(qa/'render_manifest.json').write_text(json.dumps(dict(pages=pages,images=[str(q.relative_to(O)) for q in images],visual_QA_passed=False),indent=2)+'\n')
print(json.dumps(dict(pages=pages,qa_folder=str(qa),visual_QA_pending=True)),flush=True)
