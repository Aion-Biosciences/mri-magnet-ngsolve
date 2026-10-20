"""Add one independent outer-domain doubling to the completed study."""
import json,time
from axisym import BASE,solve
path=BASE/'study_summary.json';s=json.loads(path.read_text());tags={r['tag'] for r in s['runs']};t=time.perf_counter()
for case in ['D80_H40_flat','D50_H25_best']:
    tag=f'{case}_finite_L7.68'
    if tag not in tags:
        result=solve(case_name=case,L=7.68,h=.5,order=4,tol=1e-10,boundary='finite',tag=tag)
        s['runs'].append({'tag':tag,**result})
s['wall_seconds']+=time.perf_counter()-t
path.write_text(json.dumps(s,indent=2))
