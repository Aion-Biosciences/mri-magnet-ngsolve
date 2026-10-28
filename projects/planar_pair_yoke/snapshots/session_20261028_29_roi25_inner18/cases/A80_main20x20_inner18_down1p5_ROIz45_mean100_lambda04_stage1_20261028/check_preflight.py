import json,sys,hashlib,datetime,ast
from pathlib import Path
R=Path(__file__).resolve().parent;sys.path.insert(0,str(R/'code'))
import numpy as np,psutil
from case_spec import read_case,layout,validate_config
from symmetry import expand,expansion_matrix,pairs
from constraint_tools import source,polar,chain
from fixed_roi_contract import source_disk_values_and_jacobian
c=read_case();validate_config(c);assert len(layout(c)['solids'])==21
q=np.r_[-np.ones(9),np.zeros(9)];v=expand(q)
assert v.shape==(36,) and np.all(v[:18]==-1) and np.all(v[18:]==0)
E=expansion_matrix();assert E.shape==(36,18) and len(set(i for p in pairs() for i in [p['left_index_0based'],p['right_index_0based']]))==18
assert np.max(abs(source(polar(q))-q))<1e-15
margin,jac=source_disk_values_and_jacobian(q);assert margin.shape==(9,) and jac.shape==(9,18) and np.all(margin==0)
p=np.r_[np.linspace(-2,2,9),np.linspace(.1,.9,9)];g=np.arange(18)/18
D=np.zeros((18,18));i=np.arange(9);D[i,i]=-p[9:]*np.sin(p[:9]);D[9+i,i]=p[9:]*np.cos(p[:9]);D[i,9+i]=np.cos(p[:9]);D[9+i,9+i]=np.sin(p[:9])
assert np.max(abs(chain(p,g)-D.T@g))<1e-15
S=R.parent/'A80_main20x20_inner18_equalgaps_down1p5_stage1_prepare_20261028'
names=['affine_objective.py','material_law.py','roundoff_gate.py','roi_evaluation.py','native_backend.py','solve_initial.py']
assert all((R/'code'/n).read_bytes()==(S/'code'/n).read_bytes() for n in names)
for f in R.rglob('*.py'):ast.parse(f.read_text())
jobs=[]
for proc in psutil.process_iter(['pid','name','cmdline']):
 try:
  args=' '.join(proc.info['cmdline'] or [])
  if proc.pid!=__import__('os').getpid() and 'python' in (proc.info['name'] or '').lower() and any(s in args for s in ['guard.py','runner.py','run_initial_field.py']):jobs.append({'pid':proc.pid,'command':args})
 except psutil.Error:pass
out=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),routine_PDE_FD_required=False,dimension_mapping_checks_passed=True,objective_material_solver_kernels_preserved=True,changed='Dimensions of source mapping and optimization bounds:3pairs to9pairs; no objective/material formula changes',pure_algebra_checks=True,inner_vectors_all_left=True,initial_strength=1,ROI_center_mm=c['ROI']['center_mm'],mean_floor_T=.1,geometry_validation_source='preview/geometry_validation.json',available_memory_GiB=psutil.virtual_memory().available/2**30,conflicting_jobs=jobs)
assert not jobs,jobs
(R/'results/gradient_validation.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
