"""Read-only compact progress for root and three isolated validation writers."""
from pathlib import Path
import json,monitor
R=Path(__file__).resolve().parent;out=[]
for label,p in [('main',R)]+[(x,R/'validation'/x) for x in ['base','refined','expanded']]:
 s=monitor.status(p,20);runs=sorted(s['runs'],key=lambda x:x['started_utc']);d=runs[-1] if runs else None
 if not d:out.append(dict(location=label,status='not_started',unreadable=s['unreadable_runs']));continue
 bestpath=p/'results/best_feasible.json'
 if bestpath.exists():
  import sys
  sys.path.insert(0,str(R/'code'))
  from progress_events import metrics
  b=json.loads(bestpath.read_text(encoding='utf8'))['record'];b=dict(b,mean_field_feasible=b['mean_B_T']>=.06,strength_constraints_passed=True)
  d['measurements']['best_feasible']=metrics(b,.06)
  d['measurements']['best_source']='optimizer_atomic_best_feasible; includes prior continuation seed'
 out.append(dict(location=label,run_id=d['run_id'],status=d['status'],phase=d['phase'],stage=d['stage'],substage=d['substage'],iteration=d['iteration'],evaluation=d['evaluation'],progress=d['progress'],freshness=d['freshness'],heartbeat=d['heartbeat'],resource_scope=d.get('resource_scope'),worker_resource=d.get('worker_resource'),measurements=d['measurements'],reason=d['reason'],unreadable=s['unreadable_runs']))
print(json.dumps(dict(read_utc=monitor.utc(),case=str(R),ROI_center_z_mm=40,mean_floor_mT=60,runs=out),ensure_ascii=False))
