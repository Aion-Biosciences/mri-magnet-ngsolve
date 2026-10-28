import json,shutil
from pathlib import Path
R=Path(__file__).resolve().parent
for name in ['base','refined','expanded']:
 P=R/'validation'/name;P.mkdir(exist_ok=False)
 for d in ['code','config','results','logs','meshes','evaluations','checkpoints','validation']:(P/d).mkdir()
 for f in (R/'code').glob('*.py'):shutil.copy2(f,P/'code'/f.name)
 shutil.copy2(R/'config/case.json',P/'config/case.json')
 shutil.copy2(R/'results/selected_candidate.json',P/'results/selected_candidate.json')
 shutil.copy2(R/'monitor.py',P/'monitor.py')
print('Three isolated fresh-mesh cold validation cases prepared')
