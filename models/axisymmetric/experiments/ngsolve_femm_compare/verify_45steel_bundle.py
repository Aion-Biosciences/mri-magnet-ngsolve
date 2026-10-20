"""Verify the delivered archive's test dependencies in a fresh temp directory."""
from pathlib import Path
import os,tempfile,zipfile,subprocess,json,time
import axisym as a
from study_45steel import ROOT
from optimization_run import write_json

dest=Path(tempfile.mkdtemp(prefix='ngsolve45_bundle_',dir=os.environ['TEMP'])).resolve();start=time.perf_counter();members=[]
with zipfile.ZipFile(ROOT/'45steel_reproducible_bundle.zip') as z:
    for name in z.namelist():
        keep=(('/' not in name and name.endswith('.py')) or name.startswith(('inputs/D80_H25_flat/','inputs/D80_H40_flat/','inputs/D50_H25_best/')) or name in ['adjoint/optimization_adjoint.json','adjoint/taylor_validation.json','deliverables/SHAPE_GRADIENT_NEXT_STAGE.json'])
        if not keep:continue
        target=(dest/name).resolve()
        if dest not in target.parents:raise ValueError('Unexpected archive path')
        z.extract(name,dest);members.append(name)
result=subprocess.run([str(a.BASE/'.venv/Scripts/python.exe'),'-m','pytest','-q'],cwd=dest,text=True,capture_output=True)
out={'temp_directory':str(dest),'extracted_files':len(members),'exit_code':result.returncode,'stdout':result.stdout,'stderr':result.stderr,'wall_s':time.perf_counter()-start,'scope':'Fresh archive extraction and all packaged unit tests. No second full optimization or solver sweep.'};write_json(ROOT/'bundle_validation.json',out)
print(json.dumps(out,indent=2),flush=True)
if result.returncode:raise RuntimeError('Archive replay test failed')
