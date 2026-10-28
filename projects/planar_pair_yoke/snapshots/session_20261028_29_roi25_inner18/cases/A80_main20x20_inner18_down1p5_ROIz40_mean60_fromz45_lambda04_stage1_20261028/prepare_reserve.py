"""Only after completed raw validations: preserve them and set a measured reserve."""
from pathlib import Path
import json,shutil,datetime,os
R=Path(__file__).resolve().parent
def load(p):return json.loads(p.read_text(encoding='utf8'))
def save(p,d):
 t=p.with_suffix('.pending');t.write_text(json.dumps(d,indent=2));os.replace(t,p)
values={k:load(R/'validation'/k/'results/validation.json') for k in ['base','refined','expanded']}
jobs={k:load(R/'validation'/k/'logs'/('validate_'+k+'_job.json')) for k in values}
assert all(j['status']=='completed' and j['exit_code']==0 for j in jobs.values())
o=load(R/'config/optimization.json');floor=o['mean_field_lower_bound_T'];minimum=min(v['mean_B_T'] for v in values.values());base=values['base']['mean_B_T']
assert floor==.060 and minimum<floor,'Correction is only needed for an independently observed violation'
target=floor+max(0,base-minimum)+.00005
assert target-base<.001,'Correction above1mT requires further diagnosis'
for k in values:
 d=R/'validation'/k
 shutil.copytree(d/'results',d/'results_before_reserve')
 shutil.copytree(d/'logs',d/'logs_before_reserve')
decision=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),reason='Raw independently validated mean below hard floor; keep physical floor unchanged and add measured numerical reserve',raw_means_T={k:v['mean_B_T'] for k,v in values.items()},observed_largest_mean_drop_T=base-minimum,requested_floor_T=floor,numerical_target_mean_T=target,additional_margin_T=.00005,old_parameters=load(R/'results/selected_candidate.json')['parameters'])
save(R/'results/feasibility_reserve_decision.json',decision)
o['feasibility_target_mean_T']=target;o['feasibility_reserve_reason']=decision['reason'];save(R/'config/optimization.json',o)
print(json.dumps(decision))
