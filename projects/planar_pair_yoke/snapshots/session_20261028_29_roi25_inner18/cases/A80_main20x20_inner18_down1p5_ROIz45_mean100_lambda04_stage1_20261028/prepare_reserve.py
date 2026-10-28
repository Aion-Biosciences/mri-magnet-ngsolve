import json,shutil
from pathlib import Path
R=Path(__file__).resolve().parent
for label in ['base','refined','expanded']:
 d=R/'validation'/label
 job=json.loads((d/'logs'/('validate_'+label+'_job.json')).read_text());assert job['status']=='completed' and job['exit_code']==0
 for folder in ['results','logs','checkpoints']:
  src=(d/folder).resolve();dst=(d/(folder+'_before_reserve')).resolve()
  assert src.is_relative_to(R.resolve()) and dst.is_relative_to(R.resolve()) and not dst.exists()
  src.rename(dst);src.mkdir()
 shutil.copy2(R/'runner.py',d/'runner.py')
o=json.loads((R/'config/optimization.json').read_text());o['feasibility_target_mean_T']=.10015
o['feasibility_reserve_reason']='Expanded outer boundary reduced mean by0.0886703mT; base target100.15mT gives numerical reserve, physical floor unchanged100mT'
(R/'config/optimization.json').write_text(json.dumps(o,indent=2))
print(o['feasibility_reserve_reason'])
