"""Read-only progress inspection; no process access, solves or file writes."""
import datetime,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def tail_json(path):
    if not path.exists():return None
    for line in reversed(path.read_text(encoding='utf-8').splitlines()):
        try:return json.loads(line)
        except json.JSONDecodeError:continue
    return None
def pick(row,keys):return {k:row[k] for k in keys if row and k in row}
s=json.loads((ROOT/'status.json').read_text(encoding='utf-8'));out={'status':pick(s,['utc','stage','label','epoch','optimizer_iterations','objective_evaluations','Newton_iteration','relative_residual','best_RMS_ppm','stop_reason'])}
if s.get('stage') in ('initial_solve','diagnostic_solve','meshing'):out['status']['evaluation_tag']=s.get('evaluation_tag')
out['seconds_since_status_update']=(datetime.datetime.now(datetime.timezone.utc)-datetime.datetime.fromisoformat(s['utc'])).total_seconds()
out['last_accepted']=pick(tail_json(ROOT/'results/iterations.jsonl'),['iteration','evaluation_count','epoch','utc','RMS_ppm','mean_B_T','angles_deg','gradient_norm_inf'])
out['last_completed_evaluation']=pick(tail_json(ROOT/'results/shape_evaluations.jsonl'),['utc','label','RMS_ppm','mean_B_T'])
if (ROOT/'pipeline.json').exists():out['pipeline']=pick(json.loads((ROOT/'pipeline.json').read_text()),['stage','current_script','updated_utc','error'])
print(json.dumps(out,ensure_ascii=False),flush=True)
