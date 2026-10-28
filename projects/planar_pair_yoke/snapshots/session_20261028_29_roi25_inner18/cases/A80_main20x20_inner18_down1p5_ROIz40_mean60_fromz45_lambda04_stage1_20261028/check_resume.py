from pathlib import Path
import json,sys,datetime,os
import numpy as np,psutil
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
from case_spec import validate_config,layout
def load(p):return json.loads(p.read_text(encoding='utf8'))
c=load(R/'config/case.json');o=load(R/'config/optimization.json');old=load(R/'reference/source_z45_case.json');sel=load(R/'reference/source_z45_selected_candidate.json')
validate_config(c);layout(c)
assert c['geometry_mm']==old['geometry_mm'] and c['steel']==old['steel'] and c['magnet']==old['magnet']
assert np.array_equal(o['initial_parameters'],sel['parameters']) and o['mean_field_lower_bound_T']==.06 and o['slope_weight']==.4 and o['strength_bounds']==[0.,1.]
assert c['ROI']['center_mm']==[0.,40.] and c['numerics']['local_air_strip_z_mm']==[35.,45.]
top=max(z+s/2 for (x,z),s in zip(c['geometry_mm']['inner_centers_xz_mm'],c['geometry_mm']['inner_sizes_mm']));assert top<38.5
jobs=[]
for p in psutil.process_iter(['pid','name','cmdline']):
 try:
  cmd=' '.join(p.info['cmdline'] or [])
  if p.pid!=os.getpid() and 'python' in (p.info['name'] or '').lower() and any(x in cmd for x in ['guard.py','runner.py','phase_driver.py','run_with_progress.py']):jobs.append(dict(pid=p.pid,command=cmd))
 except psutil.Error:pass
assert not jobs,jobs
d=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),physical_geometry_materials_unchanged=True,initial_parameters_exact_validated_z45=True,ROI_center_mm=[0,40],mean_floor_T=.06,local_refinement_strip_mm=[35,45],field_initialization='cold on regenerated mesh; magnetizations warm-started',available_memory_GiB=psutil.virtual_memory().available/2**30,conflicting_jobs=jobs)
(R/'results/resume_preflight.json').write_text(json.dumps(d,indent=2),encoding='utf8');print(json.dumps(d))
