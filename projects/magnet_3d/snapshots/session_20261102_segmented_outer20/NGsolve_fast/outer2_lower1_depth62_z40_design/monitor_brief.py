"""Read small existing status records; no extra numerical evaluation."""
import json
from datetime import datetime,timezone
from pathlib import Path
R=Path(__file__).resolve().parents[1]/'runs/opt_outer2_lower1_depth62_z40_20261102_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
o={'checked_utc':datetime.now(timezone.utc).isoformat()}
if (R/'condition_stage.json').exists():o['pipeline']=read(R/'condition_stage.json')
if (R/'status.json').exists():
 s=read(R/'status.json');o['optimizer']={k:s[k] for k in ('utc','stage','iteration','FEM_evaluations') if k in s}
if (R/'results/best_feasible.json').exists():
 b=read(R/'results/best_feasible.json');o['best']={k:b[k] for k in ('J','total_RMS_ppm','residual_RMS_ppm','mean_mT','gradient_norm_T_m','minimum_gap_mm')}
print(json.dumps(o))
