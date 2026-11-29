"""Read-only 104 mm geometry/ROI/reduction checks; no mesh or field solve."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'
import argparse, json, sys
from pathlib import Path
import numpy as np

P=Path(__file__).resolve().parents[1]
ap=argparse.ArgumentParser();ap.add_argument('--run',required=True);args=ap.parse_args()
R=P/'runs'/args.run;sys.path.insert(0,str(R/'code'))
import design3d as d
import design3d_full32 as full
from roi_objective import roi_points
read=lambda p:json.loads(p.read_text(encoding='utf8'))
t=read(R/'config/geometry_template.json');spec=read(R/'config/experiment.json')
result=read(R/'results/optimization_result.json')
x=np.array(spec['initial_x_rad']);xf=np.array(result['selected']['angles_rad'])
assert len(x)==len(xf)==30
for point in (x,xf):
    cfg=d.build(t,point)
    assert len(cfg['magnets'])==100 and d.valid(t,point)
    assert cfg['depth_mm']==104 and cfg['mean_floor_T']==.028
    assert cfg['objective']['gradient_weight']==4.562227340614752e-5
    assert cfg['ROI']['center_xyz_mm']==t['ROI']['center_xyz_mm']
    ex=d.expand(point);parent=full.build(t,ex)
    assert cfg['layout']==parent['layout'] and cfg['magnets']==parent['magnets']
    assert ex[27]==ex[31] and ex[28]==ex[30]
    q,w=roi_points(cfg);center=np.array(t['ROI']['center_xyz_mm'])
    radius=np.array(t['ROI']['full_dimensions_xyz_mm'])/2
    assert np.max(np.sum(((q-center)/radius)**2,axis=1))<=1+1e-12
    assert np.linalg.norm(np.average(q,weights=w,axis=0)-center)<1e-9
v=np.random.default_rng(20261104).normal(size=30);v/=np.linalg.norm(v);h=2e-6
fd=(d.constraints(t,x+h*v)-d.constraints(t,x-h*v))/(2*h)
err=float(np.linalg.norm(d.constraint_jac(t,x)@v-fd)/np.linalg.norm(fd))
assert err<1e-5
assert read(R/'independent_checks/results.json')['accepted']
print(json.dumps(dict(run=args.run,passed=True,variables=30,magnets=100,depth_mm=104,
                     ROI=t['ROI'],constraint_Jacobian_relative_error=err,
                     shared_outer_mapping_verified=True,initial_and_final_feasible=True,
                     new_field_solves=0,source_writes=0)))
