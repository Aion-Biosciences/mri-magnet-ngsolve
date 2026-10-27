from pathlib import Path
import json,zipfile,hashlib
ROOT=Path(__file__).resolve().parent
root_names=['prepare_catalog.py','evaluate_saved.py','run_evaluations.py','plot_case.py','run_plots.py','make_catalog.py','package_outputs.py','README_JA.txt','cases.json','catalog_metrics.csv','catalog_metrics.json','case_sources.csv','scope_and_exclusions.json','source_hashes_before.json','VERIFICATION.json','palette.json','main20x20_optimization_catalog_A4.pdf']
files=[ROOT/n for n in root_names]+[f for sub in ['figures','cards','data'] for f in (ROOT/sub).rglob('*') if f.is_file() and f.suffix in ['.png','.svg','.json','.npz']]
manifest={str(f.relative_to(ROOT)).replace('\\','/'):{'bytes':f.stat().st_size,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()} for f in files}
(ROOT/'DELIVERABLE_SHA256.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
zip_path=ROOT/'main20x20_reusable_figures_and_data.zip'
with zipfile.ZipFile(zip_path,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 for f in files+[ROOT/'DELIVERABLE_SHA256.json']:z.write(f,f.relative_to(ROOT))
with zipfile.ZipFile(zip_path) as z:
 assert z.testzip() is None
 for k,v in manifest.items():assert hashlib.sha256(z.read(k)).hexdigest()==v['sha256'],k
print(json.dumps({'zip_bytes':zip_path.stat().st_size,'zip_sha256':hashlib.sha256(zip_path.read_bytes()).hexdigest(),'entries':len(files)+1,'all_zip_entries_hash_verified':True}))
