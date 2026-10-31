"""Lightweight five-segment geometry/constraint checks; no NGSolve import."""
import argparse, hashlib, json, sys
from pathlib import Path
import numpy as np
p=argparse.ArgumentParser();p.add_argument('--name',required=True);args=p.parse_args()
P=Path(__file__).resolve().parents[1];R=P/'runs'/args.name;sys.path.insert(0,str(R/'code'))
from design3d import build,geometry,constraints,constraint_jac,prism_gap,INTERVALS,GROUP
read=lambda p:json.loads(p.read_text(encoding='utf8'))
spec=read(R/'config/experiment.json');t=read(R/'config/geometry_template.json');x=np.array(spec['initial_x_rad'])
cfg=build(t,x);s=cfg['layout']['solids'];mapping=cfg['segment_variables']
assert len(s)==93 and len(cfg['magnets'])==92 and len(mapping)==90 and len(x)==28
assert len(cfg['layout']['gaps'])==4275
intervals=sorted(INTERVALS.values());lengths=np.diff(np.array(intervals),axis=1).ravel()
axial_gaps=np.array([b[0]-a[1] for a,b in zip(intervals,intervals[1:])])
assert np.allclose(lengths,11.2) and np.allclose(axial_gaps,1.)
assert intervals[0][0]==-30 and intervals[-1][-1]==30
for j in range(27):assert sum(q['variable']==j for q in mapping.values())==(2 if j%3==0 else 4)
old=read(P/'runs/opt_segment3_ellipsoid_20261031_v1/results/selected_candidate.json')['angles_rad']
assert all(x[3*j]==old[2*j] and x[3*j+1]==x[3*j+2]==old[2*j+1] for j in range(9))
assert x[-1]==old[-1]
old_bounds=read(P/'runs/opt_segment3_ellipsoid_20261031_v1/config/experiment.json')['angle_bounds_rad']
assert spec['angle_bounds_rad']==[b for j in range(9) for b in [old_bounds[2*j]]*3]+[old_bounds[-1]]
limits=np.array(spec['angle_bounds_rad']);assert np.all(x>=limits[:,0]-1e-12) and np.all(x<=limits[:,1]+1e-12)
volume=0.
for item in s[3:]:
    p=np.array(item['vertices_mm']);area=.5*abs(np.sum(p[:,0]*np.roll(p[:,1],-1)-p[:,1]*np.roll(p[:,0],-1)))
    volume+=area*np.ptp(item['y_interval_mm'])
assert abs(volume-19824)<1e-8
# Deliberately overlapping x-z footprints in separate slabs must have 1 mm gap.
square=[[0,0],[2,0],[2,2],[0,2]]
a=dict(vertices_mm=square,y_interval_mm=[-5.6,5.6]);b=dict(vertices_mm=square,y_interval_mm=[6.6,17.8])
assert abs(prism_gap(a,b)-1)<1e-12 and prism_gap(a,a)<0
J=constraint_jac(t,x);d=np.random.default_rng(285).normal(size=28);d/=np.linalg.norm(d);h=1e-5
fd=(constraints(t,x+h*d)-constraints(t,x-h*d))/(2*h)
error=float(np.linalg.norm(fd-J@d)/max(np.linalg.norm(fd),1e-15))
assert J.shape==(621,28) and np.isfinite(J).all() and error<1e-5
old_roi=P/'runs/opt_segment3_ellipsoid_20261031_v1/code/roi_objective.py'
assert old_roi.read_bytes()==(R/'code/roi_objective.py').read_bytes()
assert cfg['objective']['gradient_weight']==4.562227340614752e-5
report=dict(passed=True,magnet_count=92,inner_magnets=90,variables=28,solid_count=93,prism_gap_checks=4275,
            constraint_count=621,constraint_directional_derivative_error=error,
            initial_minimum_gap_mm=cfg['layout']['minimum_inner_clearance_mm'],geometry_guard=cfg['geometry_guard'],
            segment_lengths_mm=lengths.tolist(),axial_gaps_mm=axial_gaps.tolist(),inner_volume_mm3=volume,
            initial_angle_mapping='new segment center determines old material: center, end, end',
            original_bounds_preserved=True,objective_implementation_byte_identical=True,weight_recalibrated=False,new_solves=0)
(R/'validation/static_geometry.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
