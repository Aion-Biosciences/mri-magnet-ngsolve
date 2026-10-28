import json,sys,hashlib,datetime,os
from pathlib import Path
import numpy as np,psutil
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
from case_spec import validate_config
c=json.loads((R/'config/case.json').read_text());o=json.loads((R/'config/optimization.json').read_text());old=json.loads((R/'reference/source80_case.json').read_text());sel=json.loads((R/'reference/source80_selected_candidate.json').read_text())
validate_config(c);assert o['mean_field_lower_bound_T']==.06 and o['slope_weight']==.4 and o['strength_bounds']==[0.,1.]
assert c['geometry_mm']==old['geometry_mm'] and c['ROI']==old['ROI'] and c['steel']==old['steel'] and c['magnet']==old['magnet']
assert np.array_equal(o['initial_parameters'],sel['parameters'])
jobs=[]
for p in psutil.process_iter(['pid','name','cmdline']):
 try:
  cmd=' '.join(p.info['cmdline'] or [])
  if p.pid!=os.getpid() and 'python' in (p.info['name'] or '').lower() and any(x in cmd for x in ['guard.py','runner.py']):jobs.append(dict(pid=p.pid,command=cmd))
 except psutil.Error:pass
assert not jobs,jobs
d=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),geometry_ROI_materials_unchanged=True,initial_parameters_exact_match_validated_mean80=True,mean_floor_T=.06,BLAS_threads=1,NGSolve_threads=8,conflicting_jobs=jobs,available_memory_GiB=psutil.virtual_memory().available/2**30)
(R/'results/resume_preflight.json').write_text(json.dumps(d,indent=2));print(json.dumps(d))
