"""Read-only compact progress, scoped to this case. Locks are not proof of process liveness."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads(p.read_text(encoding='utf-8'))
s=read(ROOT/'status.json')
out={k:s.get(k) for k in ('utc','stage','label','optimizer_iterations','objective_evaluations','best_RMS_ppm','Newton_iteration','relative_residual')}
out['locks']=[p.name for p in ROOT.glob('*.lock')]
dirs=[]
for p in sorted((ROOT/'validation').glob('direction_*.json')):
    q=read(p);dirs.append(dict(test=p.stem,steps=len(q['rows']),last_relative_error=q['rows'][-1]['relative_error']))
out['direction_checks']=dirs
p=ROOT/'results/iterations.jsonl'
if p.exists():
    rows=[json.loads(q) for q in p.read_text().splitlines() if q.strip()]
    if rows:out['latest_accepted']={k:rows[-1].get(k) for k in ('utc','iteration','evaluation_count','RMS_ppm','mean_B_T','xs_mm','heights_mm','elapsed_s','minimum_clearance_mm')}
p=ROOT/'logs/progress.jsonl'
if p.exists():
    rows=[json.loads(q) for q in p.read_text().splitlines() if q.strip()]
    if rows:out['latest_event']={k:rows[-1].get(k) for k in ('utc','event','label','direction','tag','iteration')}
print(json.dumps(out,ensure_ascii=False))
