"""Compact read-only local status; numerical progress is not heartbeat."""
import json
from pathlib import Path
from datetime import datetime,timezone
R=Path(__file__).resolve().parents[1]/'runs/opt_outer3_depth62_z36_20261101_v2'
def read(p):return json.loads(p.read_text(encoding='utf8'))
o={'checked_utc':datetime.now(timezone.utc).isoformat()}
for key,p in [('stage',R/'condition_stage.json'),('optimizer',R/'status.json'),('heartbeat',R/'heartbeat.json')]:
 if p.exists():o[key]=read(p)
p=R/'validation/Taylor_checks.json'
if p.exists():
 v=read(p);o['Taylor_completed']=len(v)
 if o.get('stage',{}).get('stage')=='gradient':o['Taylor_latest']={k:v[-1][k] for k in ('direction_index','step','nonlinear_residual','objectives')}
p=R/'results/best_feasible.json'
if p.exists():
 v=read(p);o['best']={k:v.get(k) for k in ('source_folder','J','mean_mT','total_RMS_ppm','residual_RMS_ppm','gradient_norm_T_m','minimum_gap_mm')}
folders=[R/'initial_evaluation/results/field',*sorted((R/'evaluations').glob('*/results/field')),*sorted((R/'results').glob('endpoint_*')),*sorted((R/'results').glob('taylor_*'))]
files=[p/'status.json' for p in folders if (p/'status.json').exists()]
if files:
 p=max(files,key=lambda p:p.stat().st_mtime);o['latest_numerical_file']=p.relative_to(R).as_posix();o['latest_numerical']=read(p)
print(json.dumps(o,ensure_ascii=True))
