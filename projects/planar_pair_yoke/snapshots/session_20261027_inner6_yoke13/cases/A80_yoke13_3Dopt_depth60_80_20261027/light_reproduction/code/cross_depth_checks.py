"""Evaluate each independently selected design at the other depth, without reoptimization."""
from pathlib import Path
import json,time,datetime,os
from concurrent.futures import ThreadPoolExecutor
from run_depth import Search
R=Path(__file__).resolve().parents[1];start=time.monotonic()
for d in [60,80]:assert json.loads((R/f'depth{d}/results/job_optimize.json').read_text())['exit_code']==0
assert not (R/'results/cross_depth_comparison.json').exists()
selected={d:json.loads((R/f'depth{d}/results/selected_candidate.json').read_text()) for d in [60,80]}
searches={d:Search(d) for d in [60,80]};rows=[]
try:
 with ThreadPoolExecutor(max_workers=2) as pool:
  fs={d:pool.submit(searches[d].evaluate,selected[140-d]['angles4_rad'],f'cross_depth_design_from{140-d}') for d in [60,80]}
  for d in [60,80]:
   cross=fs[d].result();own=selected[d]
   rows.append({'evaluation_depth_mm':d,'design_optimized_depth_mm':d,'role':'own selected candidate','metrics':own})
   rows.append({'evaluation_depth_mm':d,'design_optimized_depth_mm':140-d,'role':'other design at identical evaluation depth; cold p4 same physics','metrics':cross})
finally:
 for s in searches.values():s.close()
out={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'rows':rows,'elapsed_s':time.monotonic()-start,'scope':'Two additional cold cross-depth evaluations, not reoptimization. Four-cell matrix separates depth effect at fixed design from independent angle changes. Sub-mesh-error differences are unresolved.'}
p=R/'results/cross_depth_comparison.json';tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(out,indent=2));os.replace(tmp,p);print(json.dumps(out,indent=2))
