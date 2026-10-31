"""Compact read-only progress; wall timestamps separated from guest numerical events."""
import argparse,json
from datetime import datetime,timezone
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--name',required=True);a=p.parse_args()
R=Path(__file__).resolve().parents[1]/'runs'/a.name
def item(path,keys=None):
 if not path.exists():return None
 try:v=json.loads(path.read_text())
 except (ValueError,OSError):return dict(path=str(path),temporarily_unreadable=True)
 return dict(host_mtime_utc=datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat(),
  data={k:v.get(k) for k in keys} if keys else v)
keys=['mean_mT','total_RMS_ppm','residual_RMS_ppm','gradient_norm_T_m','J','minimum_gap_mm','nonlinear_residual','source_folder']
ev=sorted((R/'evaluations').glob('*'))
out=dict(host_now_utc=datetime.now(timezone.utc).isoformat(),status=item(R/'status.json'),
 best=item(R/'results/best_feasible.json',keys),latest_field=item(ev[-1]/'results/field/status.json') if ev else None,
 heartbeat=item(R/'heartbeat.json',['stage','workers','last_numerical_event_utc']),
 termination=item(R/'results/optimization_result.json',['termination','iterations']),
 independent=item(R/'independent_checks/results.json',['complete','accepted']))
print(json.dumps(out,ensure_ascii=False))
