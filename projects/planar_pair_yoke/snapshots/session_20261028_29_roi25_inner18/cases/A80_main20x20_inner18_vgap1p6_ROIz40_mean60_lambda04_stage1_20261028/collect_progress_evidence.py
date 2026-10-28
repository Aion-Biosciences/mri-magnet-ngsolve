"""Read finalized monitor files; no numerical evaluations or result changes."""
from pathlib import Path
import json, datetime
import monitor
R=Path(__file__).resolve().parent
out=[]
for name,folder in [('main',R)]+[(x,R/'validation'/x) for x in ['base','refined','expanded']]:
    for d in monitor.status(folder,20)['runs']:
        assert d['status'] not in ['running','starting'], (name,d['run_id'])
        out.append(dict(location=name,**{k:d.get(k) for k in ['run_id','phase','status','started_utc','finished_utc','iteration','evaluation','progress','heartbeat','measurements','resource_scope','worker_resource']}))
record=dict(checked_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),runs=out,
    heartbeat_interval_s=5,read_command='python -B read_live.py',
    semantics='Heartbeat is monitor/child liveness, not numerical progress. Current measurements are null until completed evaluation. Resource_scope labels launcher-only legacy observations.',
    scope='Progress telemetry only. FEM equations, numerical tolerances and optimization stopping rules unchanged.',
    active_case_jobs=0)
(R/'results/progress_evidence.json').write_text(json.dumps(record,indent=2),encoding='utf8')
print(json.dumps(dict(run_count=len(out),active_case_jobs=0,read_command=record['read_command'])))
