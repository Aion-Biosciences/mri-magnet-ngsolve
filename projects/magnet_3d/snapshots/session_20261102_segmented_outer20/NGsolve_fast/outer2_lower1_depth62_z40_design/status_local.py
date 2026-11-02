"""Read the existing numerical record; no heartbeat is treated as progress."""
import json
from datetime import datetime,timezone
from pathlib import Path
R=Path(__file__).resolve().parents[1]/'runs/opt_outer2_lower1_depth62_z40_20261102_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
out=dict(checked_utc=datetime.now(timezone.utc).isoformat())
for key,path in [('pipeline',R/'condition_stage.json'),('optimizer',R/'status.json')]:
 if path.exists():out[key]=read(path)
p=R/'results/best_feasible.json'
if p.exists():
 b=read(p);out['best']={k:b[k] for k in ('source_folder','J','total_RMS_ppm','residual_RMS_ppm','mean_mT','gradient_norm_T_m','minimum_gap_mm')}
files=list(R.glob('evaluations/*/results/field/status.json'))+list(R.glob('results/endpoint_*/status.json'))
if files:
 p=max(files,key=lambda p:p.stat().st_mtime);out['latest_numerical']=dict(path=p.relative_to(R).as_posix(),record=read(p))
records=[json.loads(line) for p in R.glob('evaluations/*/diagnostics/coarse/symmetry_checks.jsonl') for line in p.read_text().splitlines() if line.strip()]
out['coarse_diagnostics']=dict(checks=len(records),failures=sum(bool(q['failed']) for q in records),
 maximum_relative_asymmetry=max((q['relative_asymmetry'] for q in records),default=None))
print(json.dumps(out))
