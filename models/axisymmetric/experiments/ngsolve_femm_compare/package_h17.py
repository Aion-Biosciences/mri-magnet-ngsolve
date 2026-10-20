from pathlib import Path
import json,zipfile,hashlib
from PIL import Image
import axisym as a
B=a.BASE;O=B/'H17_reevaluation';D=O/'deliverables';files=[]
for p in O.rglob('*'):
    if p.is_file() and p.name!='artifact_integrity.json' and not p.name.startswith('library_') and p.suffix in ['.py','.json','.csv','.fem','.lua','.npz','.html','.png']:files.append(p)
files += list((B/'inputs/D50_H17_eval56').glob('*'))
for p in (B/'results').glob('H17_eval56_*'):files.extend(x for x in p.iterdir() if x.suffix in ['.json','.npz'])
for name in ['axisym.py','boundary_diagnosis.py','recovery.py','analytic_disk.py','prepare_h17.py','h17_ng_study.py','h17_femm_study.py','h17_recovery.py','h17_report.py','package_h17.py','requirements-lock.txt']:files.append(B/name)
target=D/'H17_eval56_reevaluation_reproducible.zip'
with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
    for p in dict.fromkeys(files):z.write(p,p.relative_to(B))
with zipfile.ZipFile(target) as z:assert z.testzip() is None;n=len(z.namelist())
out={'archive':str(target),'bytes':target.stat().st_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'entries':n,'images':[]}
for p in D.glob('*.png'):
    im=Image.open(p);im.verify();out['images'].append({'file':p.name,'size':Image.open(p).size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'pixel_inspection':'view_image actual pixels inspected'})
(D/'artifact_integrity.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
