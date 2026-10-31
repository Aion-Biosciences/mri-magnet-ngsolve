"""One-thread diagnostic negative test and exact ROI/geometry invariants."""
import argparse, importlib.util, json, os, sys, hashlib
from pathlib import Path
import numpy as np
ap=argparse.ArgumentParser();ap.add_argument('--name',required=True);a=ap.parse_args()
P=Path(__file__).resolve().parents[1];R=P/'runs'/a.name;old=P/'runs/opt_segment5_depth80_20261031_v1'
sys.path.insert(0,str(R/'code'))
read=lambda p:json.loads(p.read_text())
def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
from design3d import build
from roi_objective import roi_points,values_and_derivative
oldroi=load('oldroi',old/'code/roi_objective.py')
t=read(R/'config/geometry_template.json');spec=read(R/'config/experiment.json');x=spec['initial_x_rad']
assert x==read(old/'results/selected_candidate.json')['angles_rad']
assert spec['angle_bounds_rad']==read(old/'config/experiment.json')['angle_bounds_rad']
cfg=build(t,x);prior=build(read(old/'config/geometry_template.json'),x)
assert cfg['layout']==prior['layout'] and cfg['magnets']==prior['magnets']
assert cfg['steel']==prior['steel'] and cfg['objective']==prior['objective']
assert len(cfg['magnets'])==92 and cfg['depth_mm']==80
assert cfg['ROI']['center_xyz_mm']==[0,0,40] and cfg['ROI']['center_mm']==[0,40]
pts,w=roi_points(cfg);wn=w/w.sum();center=wn@pts;axes=np.array([7.5,5,1.5])
volume=4*np.pi/3*np.prod(axes);cov=(pts-center).T@(wn[:,None]*(pts-center))
assert np.max(np.abs(center-[0,0,40]))<1e-11
assert abs(w.sum()/volume-1)<1e-12 and np.max(np.abs(cov-np.diag(axes**2/5)))<1e-10
assert np.max(np.sum(((pts-[0,0,40])/axes)**2,axis=1))<=1
B=np.column_stack([.05+1e-4*pts[:,0]+1e-6*pts[:,2]**2,np.ones(len(pts))*.002,np.ones(len(pts))*.003])
new,dn,ww=values_and_derivative(B,w,pts,cfg['objective']);orig,do,_=oldroi.values_and_derivative(B,w,pts,cfg['objective'])
assert np.array_equal(dn,do)
for k,v in orig.items():
 if isinstance(v,(int,float)):assert new[k]==v,(k,new[k],v)
import ngsolve as ng
import ngsolve.gpu
import gpu_coarse
ng.SetNumThreads(1);gpu_coarse.load()
dest=R/'validation/synthetic_asymmetry';dest.mkdir(exist_ok=False)
os.environ['NGSOLVE_CUDSS_DIAGNOSTIC_DIR']=str(dest)
mat=np.array([[4.,1.,0.],[1.+1e-8,3.,0.],[0.,0.,2.]])
ii,jj=np.nonzero(mat);m=ng.la.SparseMatrixd.CreateFromCOO(ii.tolist(),jj.tolist(),mat[ii,jj].tolist(),3,3)
try:m.Inverse(inverse='cudss')
except Exception as exc:message=str(exc)
else:raise AssertionError('Nonsymmetric matrix was accepted')
assert 'requires numerically symmetric values' in message
meta=read(next(dest.glob('coarse_*.json')));prefix=dest/f"coarse_{meta['pid']}_{meta['sequence']}"
rows=np.fromfile(str(prefix)+'_rowptr.u64',dtype='<u8');cols=np.fromfile(str(prefix)+'_colind.i32',dtype='<i4');values=np.fromfile(str(prefix)+'_values.f64',dtype='<f8')
restored=np.zeros((3,3))
for i in range(3):
 for k in range(int(rows[i]),int(rows[i+1])):restored[i,cols[k]]=values[k]
assert np.array_equal(restored,mat) and meta['matrix_dump_saved'] and meta['failed']
assert meta['diff']==float(np.max(np.abs(mat-mat.T))) and meta['norm']==4. and meta['relative_threshold']==1e-12
smoke=read(R/'results/diagnostic_smoke/result.json');assert smoke['complete']
report=dict(passed=True,geometry_and_magnetization_identical=True,angle_bounds_identical=True,
 ROI_center_mm=center.tolist(),ROI_volume_mm3=float(w.sum()),ROI_covariance_mm2=cov.tolist(),
 objective_math_and_derivative_identical=True,synthetic_failure=meta,synthetic_exception=message,
 diagnostic_smoke_max_true_residual=max(v['true_residual'] for v in smoke['records']),
 diagnostic_smoke_max_action_error=max(v['device_preconditioner_relative_error'] for v in smoke['records']),
 numerical_guard_unchanged=True,root_cause_fixed=False)
(R/'validation/ROI_and_diagnostics_preflight.json').write_text(json.dumps(report,indent=2)+'\n')
manifest={f.relative_to(R).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in (R/'code').iterdir() if f.is_file()}
(R/'validation/code_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
marker=read(R/'validation/segmented_configuration.json');marker['diagnostic_build_pending']=False
(R/'validation/segmented_configuration.json').write_text(json.dumps(marker,indent=2)+'\n')
print(json.dumps(report))
