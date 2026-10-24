"""Record only directly observed managed execution-session states."""
import argparse,datetime,json
from pathlib import Path
R=Path(__file__).resolve().parents[1]
ap=argparse.ArgumentParser();ap.add_argument('action',choices=['start','finish']);ap.add_argument('id',type=int);ap.add_argument('--task',default='');ap.add_argument('--kind',choices=['numerical','rendering','administrative'],default='numerical');ap.add_argument('--exit-code',type=int);a=ap.parse_args()
p=R/'results/execution_sessions.json';s=json.loads(p.read_text(encoding='utf-8'));now=datetime.datetime.now(datetime.timezone.utc).isoformat()
if a.action=='start':
    assert not any(q['id']==a.id for q in s['sessions'])
    s['sessions'].append(dict(id=a.id,task=a.task,kind=a.kind,status='running',observed_utc=now))
else:
    assert a.exit_code is not None
    q=next(q for q in s['sessions'] if q['id']==a.id);q.update(status='exited',exit_code=a.exit_code,observed_utc=now)
s.update(active_owned_sessions=sum(q['status']=='running' for q in s['sessions']),all_owned_execution_sessions_exited=all(q['status']=='exited' for q in s['sessions']),all_owned_numerical_sessions_exited=all(q['status']=='exited' for q in s['sessions'] if q['kind']=='numerical'))
p.write_text(json.dumps(s,indent=2),encoding='utf-8');print(json.dumps(dict(active=s['active_owned_sessions'],observed_session=a.id,action=a.action)))
