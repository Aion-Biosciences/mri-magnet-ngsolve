"""Correct inherited center-only reporting; objective and saved field unchanged."""
import argparse,hashlib,json,shutil
from pathlib import Path
import numpy as np
p=argparse.ArgumentParser();p.add_argument('--name',required=True);a=p.parse_args()
R=Path(__file__).resolve().parents[1]/'runs'/a.name
backup=R/'validation/center_reporting_before';backup.mkdir(exist_ok=False)
read=lambda p:json.loads(p.read_text())
def write(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
shutil.copy2(R/'validation/code_manifest.json',backup/'code_manifest.json')
for folder in [R,R/'baseline']:
 f=folder/'code/evaluate_gpu_candidate.py';s=f.read_text();assert s.count('B(mesh(0,0,.035))')==1
 shutil.copy2(f,backup/(folder.name+'_evaluate_gpu_candidate.py'))
 f.write_text(s.replace('B(mesh(0,0,.035))',"B(mesh(*(np.asarray(cfg['ROI']['center_xyz_mm'])*.001)))"))
 if folder.name=='baseline':
  m=folder/'worker_code_manifest.json';shutil.copy2(m,backup/'baseline_worker_code_manifest.json')
  v=read(m);v['files']['evaluate_gpu_candidate.py']=sha(f);write(m,v)
axis=np.genfromtxt(R/'initial_evaluation/axis.csv' if (R/'initial_evaluation/axis.csv').exists() else R/'initial_evaluation/results/field/axis.csv',delimiter=',',names=True)
row=axis[np.argmin(abs(axis['z_mm']-40.))];assert row['z_mm']==40.
for label,path in [('initial',R/'initial_evaluation/fit_result.json'),('output',R/'output/initial_evaluation.json'),('baseline',R/'baseline/fit_result.json')]:
 v=read(path);write(backup/(label+'_fit_result.json'),v)
 v.update(center_mT=float(row['Bnorm_mT']),center_Bxyz_mT=[float(row[k]) for k in ('Bx_mT','By_mT','Bz_mT')],
  center_xyz_mm=[0,0,40],center_reporting_corrected_from_saved_axis=True)
 write(path,v)
write(R/'validation/code_manifest.json',{f.relative_to(R).as_posix():sha(f) for f in (R/'code').iterdir() if f.is_file()})
write(R/'validation/center_reporting_correction.json',dict(old_reporting_point_mm=[0,0,35],new_reporting_point_mm=[0,0,40],
 center_mT=float(row['Bnorm_mT']),source='Saved axis row at z40; no new solve',objective_and_field_unchanged=True,
 initial_worker_original_code_preserved=True,baseline_worker_not_yet_started=True))
print(json.dumps(dict(center_mT=float(row['Bnorm_mT']),objective_unchanged=True)))
