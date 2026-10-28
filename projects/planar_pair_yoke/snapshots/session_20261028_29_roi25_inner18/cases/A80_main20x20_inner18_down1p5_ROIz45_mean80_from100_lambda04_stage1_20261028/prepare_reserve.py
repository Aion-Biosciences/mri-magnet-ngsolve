"""Optional conservative feasibility margin informed by the preceding same-geometry boundary check."""
from pathlib import Path
import json
R=Path(__file__).resolve().parent
job=json.loads((R/'logs/optimize_base_job.json').read_text());assert job['status']=='completed' and job['exit_code']==0
selected=json.loads((R/'results/selected_candidate.json').read_text());mean=selected['record']['mean_B_T']
o=json.loads((R/'config/optimization.json').read_text());assert o['mean_field_lower_bound_T']==.08
d=dict(physical_floor_unchanged_T=.08,optimizer_mean_T=mean,needed=mean<.08015,prior_same_geometry_boundary_mean_shift_mT=-.088721293106872,source='reference/source100_summary.json',reason='Conservative angle-only reserve from prior100mT same-geometry boundary sensitivity; final80mT design must still pass independent cold/fine/outer checks')
(R/'results/feasibility_reserve_decision.json').write_text(json.dumps(d,indent=2))
if d['needed']:
 o['feasibility_target_mean_T']=.08015;o['feasibility_reserve_reason']=d['reason'];(R/'config/optimization.json').write_text(json.dumps(o,indent=2))
print(json.dumps(d))
