"""Bounded read-only progress snapshot; no solver or writes."""
from pathlib import Path
import json
R=Path(__file__).resolve().parents[1]
s=json.loads((R/'results/status.json').read_text(encoding='utf-8'))
out={k:s.get(k) for k in ['stage','iteration','state_evaluations','objective_evaluations','z_mm','best_z_mm','B_mT','Newton_iteration','relative_residual','updated_utc']}
if (R/'checkpoints/best.json').exists():
    b=json.loads((R/'checkpoints/best.json').read_text())
    out['saved_best']={'z_mm':b['z_mm'],'B_mT':b['B_native_T']*1000,'maximum_strength':max(b['strengths'])}
if (R/'results/iterations.jsonl').exists():
    q=json.loads((R/'results/iterations.jsonl').read_text().splitlines()[-1])
    out['last_callback']={'feasible':q['fitted_constraint_feasible'],'maximum_strength':max(q['strengths']),'g_uT_per_mm':[v*1e6 for v in q['gradient_T_per_mm']],'elapsed_s':q['elapsed_s']}
print(json.dumps(out,indent=2))
