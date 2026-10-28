"""Read-only compact parent/worker progress. Heartbeat is not numerical advance."""
from pathlib import Path
import json,datetime
import monitor
R=Path(__file__).resolve().parent
def read(p):
 try:return json.loads(p.read_text(encoding='utf8'))
 except (FileNotFoundError,PermissionError,json.JSONDecodeError):return None
out={'read_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'case':str(R),'runs':[]}
for q in monitor.status(R,1)['runs']:
 out['runs'].append({k:q.get(k) for k in ['status','phase','stage','iteration','evaluation','progress','heartbeat','reason']})
active=read(R/'active_batch.json');out['batch']=active
if active:
 out['workers']=[]
 for d in active.get('workers',[]):
  s=read(Path(d)/'status.json') or {};j=read(Path(d)/'job.json') or {}
  out['workers'].append({'folder':d,'pid':j.get('pid'),'worker_state_utc':s.get('utc'),'stage':s.get('stage'),'substage':s.get('substage'),'Newton_iteration':s.get('Newton_iteration'),'relative_residual':s.get('relative_residual')})
for k in ['initial_candidate','best_feasible','selected_candidate']:
 b=read(R/'results'/f'{k}.json')
 if b:
  v=b['record'];out[k]={'measured_utc':v['utc'],'outer_deg':b['outer_angle_deg'],'mean_mT':v['mean_B_T']*1000,'weighted_RMS_ppm':v['weighted_RMS_ppm'],'residual_RMS_ppm':v['residual_RMS_ppm'],'total_RMS_ppm':v['RMS_ppm'],'minimum_gap_mm':v['layout']['minimum_inner_clearance_mm']}
h=read(R/'results/history.json')
if h:out['history_tail']=h[-2:]
print(json.dumps(out))
