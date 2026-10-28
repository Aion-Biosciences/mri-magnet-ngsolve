"""Separate all validation writers; share base mesh read-only."""
from pathlib import Path
import argparse,json,shutil,hashlib
R=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('--sync',action='store_true');a=p.parse_args()
for label in ['base','refined','expanded']:
 d=R/'validation'/label
 if not a.sync:
  d.mkdir(parents=True,exist_ok=False)
  for sub in ['results','checkpoints','logs','meshes','plots','config','preview','reference']:(d/sub).mkdir()
  shutil.copytree(R/'code',d/'code')
  shutil.copy2(R/'preview/geometry_config.json',d/'preview/geometry_config.json')
  for n in ['runner.py','run_with_progress.py','monitor.py','phase_driver.py']:shutil.copy2(R/n,d/n)
 else:
  # Copy only terminal, atomically finalized candidate. No producer is writing it.
  for n in ['selected_candidate.json','optimizer_result.json']:shutil.copy2(R/'results'/n,d/'results'/n)
 for n in ['case.json','optimization.json']:shutil.copy2(R/'config'/n,d/'config'/n)
 o=json.loads((d/'config/optimization.json').read_text());o['mesh_file']=str(R/'meshes/base/mesh.vol' if label=='base' else d/'meshes'/label/'mesh.vol');o['initial_solution']=None
 (d/'config/optimization.json').write_text(json.dumps(o,indent=2),encoding='utf8')
 print(label,'synced' if a.sync else 'prepared')
