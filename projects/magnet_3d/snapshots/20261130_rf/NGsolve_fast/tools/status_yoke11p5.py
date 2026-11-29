"""Read small status/summary records; no process mutations or numerical work."""
from pathlib import Path
import datetime,json
R=Path(__file__).resolve().parents[1]/'runs/opt_yoke11p5_outer16_innerup0p5_depth70_roi36_cpu4_20261107_v1'
print('now_UTC',datetime.datetime.now(datetime.timezone.utc).isoformat())
for name in ('status_pipeline.json','validation/current_stage.json','status_optimization.json','optimization_summary.json'):
    p=R/name
    if p.exists():
        d=json.loads(p.read_text());print(name,json.dumps({k:v for k,v in d.items() if not isinstance(v,(dict,list))}))
p=R/'best_feasible.json'
if p.exists():
    b=json.loads(p.read_text());m=b['result']['metrics']
    print('best',b['label'],json.dumps({k:m[k] for k in ('J','mean_mT','total_RMS_ppm','residual_RMS_ppm','gradient_norm_T_m')}))
p=R/'logs/optimization.jsonl'
if p.exists():
    rows=[json.loads(l) for l in p.read_text().splitlines() if l.strip()]
    it=[v for v in rows if v['event']=='iteration']
    if it:print('last_iteration',json.dumps({k:v for k,v in it[-1].items() if k not in ('metrics','angles_deg')}))
    print('latest_log',json.dumps({k:v for k,v in rows[-1].items() if k not in ('metrics','angles_deg','q','gradients')}))
    p=R/'logs/optimization_console.log'
    if p.exists():print('console_tail','\n'.join(p.read_text().splitlines()[-2:])[:1400])
else:
    p=R/'logs/initial_validation_console.log'
    if p.exists():print('recent_validation','\n'.join(p.read_text().splitlines()[-3:])[:2200])
for name in ('cold','p5','outer','ROI_quadrature'):
    p=R/f'validation/final_{name}.json'
    if p.exists():
        d=json.loads(p.read_text());print('final_'+name,json.dumps({k:d[k] for k in ('passed','delta','errors','nonlinear_relative_residual') if k in d}))
