"""Copy only fixed reference inputs; never modify the source study."""
import json, hashlib, shutil
from pathlib import Path
from datetime import datetime, timezone
import psutil
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT.parent/'A60_3D_depth60_fixed12_20261023_0800'
files=['config/case3d.json','code/material_inverse.py','code/postprocess3d.py','inputs_2d/material_law.py']
for tag in ['depth60_coarse_p2','depth60_boundary480_p4']:
    files += [f'runs/{tag}/{f}' for f in ['mesh.vol','potential.sol','model.json','request.json','result.json']]
manifest=[]
for rel in files:
    src=SOURCE/rel
    dest=ROOT/(rel.replace('runs/','inputs/',1) if rel.startswith('runs/') else rel)
    dest.parent.mkdir(parents=True,exist_ok=True)
    sha=hashlib.sha256(src.read_bytes()).hexdigest()
    if dest.exists():
        assert hashlib.sha256(dest.read_bytes()).hexdigest()==sha
    else: shutil.copy2(src,dest)
    assert hashlib.sha256(dest.read_bytes()).hexdigest()==sha
    manifest.append({'source':str(src),'copy':str(dest.relative_to(ROOT)),'bytes':src.stat().st_size,'sha256':sha})
(ROOT/'results').mkdir(exist_ok=True)
(ROOT/'provenance.json').write_text(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'sources':manifest},indent=2)+'\n')
active=[]
for p in psutil.process_iter(['pid','name','cmdline','cpu_times','create_time']):
    try:
        if (p.info['name'] or '').lower() in ['python.exe','pythonw.exe']:
            args=' '.join(p.info['cmdline'] or [])
            if 'task-3' in args or 'ngsolve' in args:
                active.append({'pid':p.pid,'command':args,'created':p.info['create_time'],'cpu_seconds':sum(p.info['cpu_times'][:2])})
    except (psutil.AccessDenied,psutil.NoSuchProcess): pass
print(json.dumps({'copied':len(manifest),'active_related_python':active,'available_RAM_GiB':psutil.virtual_memory().available/1024**3}))
