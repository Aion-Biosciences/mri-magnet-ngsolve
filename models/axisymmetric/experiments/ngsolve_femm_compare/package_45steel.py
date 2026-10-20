"""Build a new local bundle without modifying previous deliverables/Library."""
from pathlib import Path
import zipfile,hashlib,json
import axisym as a
from study_45steel import ROOT
from optimization_run import write_json

scripts=['axisym.py','shape_adjoint.py','shape_safety.py','optimization_run.py','optimize_small.py','material_law.py','study_45steel.py','validate_45steel.py','report_45steel.py','audit_45steel.py','test_material_law.py','test_axisym.py','test_shape_safety.py','test_optimization_stop.py','requirements-lock.txt','requirements.txt','reproduce_45steel.ps1','REPRODUCE_45STEEL.txt']
paths=[a.BASE/f for f in scripts]+list((a.BASE/'inputs/D80_H25_flat').glob('*'))
paths += [a.BASE/f for f in ['conditions_45steel.py','baseline_45steel_fine.py']]
paths += [a.BASE/f for f in ['test_boundary_diagnosis.py','test_recovery.py','analytic_disk.py','recovery.py']]
for case in ['D80_H40_flat','D50_H25_best']:paths += [p for p in (a.BASE/'inputs'/case).glob('*') if p.suffix in ['.csv','.json','.fem']]
paths += [a.BASE/'adjoint'/f for f in ['optimization_adjoint.json','taylor_validation.json']]
paths += [a.BASE/'deliverables/SHAPE_GRADIENT_NEXT_STAGE.json',a.BASE/'verification/material45_tests.xml']
paths += [p for p in ROOT.rglob('*') if p.is_file() and p.suffix not in ['.zip','.pdf','.xml'] and p.name!='ma2015_table3.png' and 'sources' not in p.parts]
validation=json.loads((ROOT/'independent_validation.json').read_text())
for j in validation['jobs']:
    folder=a.BASE/'results'/j['tag'];paths += list(folder.glob('*'))
for folder in ['D80_H25_45steel_old_shape','D80_H25_45steel_new_shape']:paths+=list((a.BASE/'inputs'/folder).glob('*'))
paths += [p for p in a.BASE.glob('material45_*.log') if p.is_file()]
paths=sorted(set(p for p in paths if p.is_file()))
dest=ROOT/'45steel_reproducible_bundle.zip'
with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for p in paths:z.write(p,p.relative_to(a.BASE).as_posix())
with zipfile.ZipFile(dest) as z:
    assert z.testzip() is None;count=len(z.infolist())
write_json(ROOT/'package_receipt.json',{'path':str(dest),'bytes':dest.stat().st_size,'sha256':hashlib.sha256(dest.read_bytes()).hexdigest(),'entries':count,'zip_integrity_checked':True,'uploaded':False,'copyright_sources':'Original full article/PDF/XML/page image omitted; authoritative URLs and hashes retained in provenance audit. Tabulated material data and generated analyses included.'})
print(dest,dest.stat().st_size,count,flush=True)
