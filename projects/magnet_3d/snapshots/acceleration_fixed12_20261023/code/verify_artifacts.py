"""Final non-solver checks; do not start numerical work."""
import ast,json,hashlib,importlib.metadata as md,os
from pathlib import Path
from datetime import datetime,timezone
import psutil
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
syntax=[]
for p in (ROOT/'code').glob('*.py'):
    ast.parse(p.read_text(encoding='utf-8'));syntax.append(str(p.relative_to(ROOT)))
source_check=[]
for e in json.loads((ROOT/'provenance.json').read_text())['sources']:
    src=Path(e['source']);copy=ROOT/e['copy'];sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    ok=sha(src)==sha(copy)==e['sha256'];assert ok;source_check.append({'copy':e['copy'],'unchanged':ok})
png=ROOT/'figures/acceleration_summary.png'
with Image.open(png) as im:size=im.size;im.verify()
pdf=ROOT/'figures/acceleration_summary.pdf';data=pdf.read_bytes()
assert data.startswith(b'%PDF-') and b'%%EOF' in data[-1024:]
active=[]
for p in psutil.process_iter(['pid','name','cmdline']):
    try:
        args=' '.join(p.info['cmdline'] or [])
        if (p.info['name'] or '').lower() in ['python.exe','pythonw.exe'] and ROOT.name in args and any('/'+n in args.replace('\\','/') for n in ['benchmark.py','forward.py','compile_followup.py','validate_global_split.py']):
            active.append({'pid':p.pid,'command':args})
    except (psutil.AccessDenied,psutil.NoSuchProcess):pass
assert not active
check={'utc':datetime.now(timezone.utc).isoformat(),'python_AST_passed':syntax,'sources_preserved':source_check,
       'PNG_pixels':size,'PNG_visual_check':'Viewed in tool; labels and timing bars readable, no clipping',
       'PDF_header_and_EOF_valid':True,'PDF_independent_rendering':'Not performed; no retry of prior Windows rendering policy restriction.',
       'active_numeric_workers':active,'packages':{p:md.version(p) for p in ['ngsolve','netgen-mesher','numpy','scipy','psutil','matplotlib','pillow']}}
(ROOT/'results/artifact_checks.json').write_text(json.dumps(check,indent=2)+'\n')
manifest=[]
for p in sorted(ROOT.rglob('*')):
    if p.is_file() and p.name!='artifact_manifest.json':manifest.append({'path':str(p.relative_to(ROOT)),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
(ROOT/'artifact_manifest.json').write_text(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'files':manifest},indent=2)+'\n')
print(json.dumps({'source_files_preserved':len(source_check),'AST_files':len(syntax),'files_indexed':len(manifest),'total_MiB':sum(e['bytes'] for e in manifest)/1024**2,'active_numeric_workers':active,'PNG':size}))
