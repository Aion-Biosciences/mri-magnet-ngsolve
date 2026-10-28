from pathlib import Path
import json,monitor
R=Path(__file__).resolve().parent
rows=[]
for name,P in [('main',R)]+[(n,R/'validation'/n) for n in ['base','refined','expanded']]:
 runs=monitor.status(P,20)['runs']
 if not runs:continue
 s=max(runs,key=lambda x:x['started_utc']);row={k:s.get(k) for k in ['status','phase','stage','substage','iteration','evaluation','progress','heartbeat','reason']};row['case']=name
 row['best_feasible']=s['measurements']['best_feasible'];rows.append(row)
H=R/'results/history.json';history=json.loads(H.read_text())[-2:] if H.exists() else []
B=R/'results/best_feasible.json';best=json.loads(B.read_text())['record'] if B.exists() else None
print(json.dumps(dict(read_utc=monitor.utc(),runs=rows,history_tail=history,best_record=None if best is None else {k:best.get(k) for k in ['utc','epoch','label','mean_B_T','weighted_RMS_ppm','residual_RMS_ppm','RMS_ppm']})))
