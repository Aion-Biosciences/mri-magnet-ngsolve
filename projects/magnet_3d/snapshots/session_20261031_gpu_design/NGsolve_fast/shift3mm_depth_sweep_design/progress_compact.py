"""Read-only progress across the three authorized independent runs."""
import json
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1]
def read(p):
 try:return json.loads(p.read_text())
 except (OSError,ValueError):return {}
rows=[]
for depth in (60,80,100):
 R=P/'runs'/f'opt_shift3mm_depth{depth}_z40_20261031_v1'
 stage=read(R/'condition_stage.json');s=read(R/'status.json');best=read(R/'results/best_feasible.json')
 state=R/'status.json';ev=sorted((R/'evaluations').glob('*'))
 field=read(ev[-1]/'results/field/status.json') if ev else {}
 independent=[(c,read(R/'results'/('endpoint_'+c)/'status.json')) for c in ('cold','p5','outer')]
 rows.append(dict(depth_mm=depth,stage=stage.get('stage','prepared'),stage_status=stage.get('status'),iteration=s.get('iteration'),
  log_host_utc=datetime.fromtimestamp(state.stat().st_mtime,timezone.utc).isoformat() if state.exists() else None,
  best={k:best.get(k) for k in ('total_RMS_ppm','residual_RMS_ppm','mean_mT','gradient_norm_T_m','J','minimum_gap_mm')},
  latest_field={k:field.get(k) for k in ('stage','iteration','relative_residual')},
  independent={c:{k:q.get(k) for k in ('stage','iteration','relative_residual')} for c,q in independent if q}))
print(json.dumps(dict(host_utc=datetime.now(timezone.utc).isoformat(),conditions=rows)))
