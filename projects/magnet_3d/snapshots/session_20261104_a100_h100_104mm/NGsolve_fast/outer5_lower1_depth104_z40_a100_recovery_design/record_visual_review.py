"""Record the completed human-visible artifact inspection performed in this task."""
import json,hashlib
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer5_lower1_depth104_z40_a100_20261103_v2';O=R/'output';pdf=O/'pdf/magnet_optimization_depth104_ROI40_A100_recovery_report.pdf'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
v=dict(reviewed_utc=datetime.now(timezone.utc).isoformat(),PDF_pages=12,render_folder='qa_render_2',render_dpi=100,all_pages_visually_reviewed=True,figures_visually_reviewed=True,
 PDF_review='All 12 pages of render 1 inspected. Render 2 differs only on pages 1,8,9; those pages separately inspected. Other nine rendered page hashes are identical.',
 checked=['Japanese text is readable; no missing glyphs/overlap/clipping','100 magnets, full depth104, ROI z40, 30 angle variables','Actual orthographic equal-scale geometry and distinct 1mm air slits / connected 3mm bottom','Raw vs detrended RMS and restart vs original initial point distinguished','Field colorbar units/logarithmic scale and actual vector streamlines','p4/p5 axis comparison, local derivative vs volume fit, near-field accuracy caveat','Iteration limit is not optimization convergence','Measured stage time, terminal sensitivity and postprocessing retry included','Minimum gap margin 0.799 micrometre does not certify manufacturing tolerance'],
 corrections=['Axis Japanese font unavailable on Linux; regenerated on Deer from unchanged saved samples. Remote plot originals preserved.','Report timing and independent validation details added, affected pages re-rendered and reviewed.'],numerical_results_modified=False,pdf_sha256=sha(pdf))
old={p.name:sha(p) for p in (O/'pdf/qa_render_1').glob('page-*.png')};new={p.name:sha(p) for p in (O/'pdf/qa_render_2').glob('page-*.png')};assert len(old)==len(new)==12;assert {k for k in new if old.get(k)!=new[k]}=={'page-01.png','page-08.png','page-09.png'}
(R/'validation/visual_review.json').write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf8');print(json.dumps(v,ensure_ascii=True))
