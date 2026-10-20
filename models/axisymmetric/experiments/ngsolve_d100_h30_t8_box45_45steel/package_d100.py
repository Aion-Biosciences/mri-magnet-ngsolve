"""Build an auditable archive; do not copy environments or full source articles."""
from pathlib import Path
import json,hashlib,zipfile,csv,platform,time
import ngsolve
from material_law import SteelLaw
BASE=Path(__file__).resolve().parent
OUT=BASE/'deliverables';target=OUT/'D100_H30_T8_45steel_reproducible_bundle.zip'
if target.exists():raise SystemExit('Refusing to replace an existing archive')
start=time.perf_counter();sources=BASE/'sources';sources.mkdir(exist_ok=True)
metadata={}
for mat in ['sensors2024','ma2015']:
    law=SteelLaw(mat);metadata[mat]=law.metadata
    with (sources/f'{mat}_BH.csv').open('w',newline='') as f:
        writer=csv.writer(f);writer.writerow(['B_T','H_A_m']);writer.writerows(law.bh)
(sources/'material_sources.json').write_text(json.dumps(metadata,indent=2))
files=list(BASE.glob('*.py'))+[BASE/'requirements-lock.txt',BASE/'README_D100_H30_T8.md']
for sub in ['inputs','fixtures','adjoint','study','results','verification','sources','deliverables']:
    files.extend(f for f in (BASE/sub).rglob('*') if f.is_file() and f.suffix not in ['.zip','.pyc'] and '__pycache__' not in f.parts)
files.extend(BASE.glob('*.log'));files.extend(BASE.glob('pipeline_status.json'));files=sorted(set(files))
manifest={'Python':platform.python_version(),'NGSolve':ngsolve.__version__,'created_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'files':[{'path':f.relative_to(BASE).as_posix(),'bytes':f.stat().st_size,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()} for f in files]}
(OUT/'content_manifest.json').write_text(json.dumps(manifest,indent=2));files.append(OUT/'content_manifest.json')
with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for f in files:z.write(f,f.relative_to(BASE).as_posix())
with zipfile.ZipFile(target) as z:
    bad=z.testzip();assert bad is None,bad;entries=len(z.infolist())
receipt={'file':str(target),'bytes':target.stat().st_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'entries':entries,'zip_crc_check':'passed','packaging_wall_s':time.perf_counter()-start}
(OUT/'package_receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2))
