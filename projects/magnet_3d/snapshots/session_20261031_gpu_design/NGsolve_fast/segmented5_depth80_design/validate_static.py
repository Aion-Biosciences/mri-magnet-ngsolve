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
assert np.allclose(lengths,15.2) and np.allclose(axial_gaps,1.)
assert intervals[0][0]==-40 and intervals[-1][-1]==40
for j in range(27):assert sum(q['variable']==j for q in mapping.values())==(2 if j%3==0 else 4)
old=read(P/'runs/opt_segment5_ellipsoid_20261031_v1/results/selected_candidate.json')['angles_rad']
assert x.tolist()==old
assert x[-1]==old[-1]
old_bounds=read(P/'runs/opt_segment5_ellipsoid_20261031_v1/config/experiment.json')['angle_bounds_rad']
assert spec['angle_bounds_rad']==old_bounds
limits=np.array(spec['angle_bounds_rad']);assert np.all(x>=limits[:,0]-1e-12) and np.all(x<=limits[:,1]+1e-12)
volume=0.
for item in s[3:]:
    p=np.array(item['vertices_mm']);area=.5*abs(np.sum(p[:,0]*np.roll(p[:,1],-1)-p[:,1]*np.roll(p[:,0],-1)))
    volume+=area*np.ptp(item['y_interval_mm'])
assert abs(volume-26904)<1e-8
# Deliberately overlapping x-z footprints in separate slabs must have 1 mm gap.
square=[[0,0],[2,0],[2,2],[0,2]]
a=dict(vertices_mm=square,y_interval_mm=[-7.6,7.6]);b=dict(vertices_mm=square,y_interval_mm=[8.6,23.8])
assert abs(prism_gap(a,b)-1)<1e-12 and prism_gap(a,a)<0
J=constraint_jac(t,x);d=np.random.default_rng(285).normal(size=28);d/=np.linalg.norm(d);h=1e-5
fd=(constraints(t,x+h*d)-constraints(t,x-h*d))/(2*h)
error=float(np.linalg.norm(fd-J@d)/max(np.linalg.norm(fd),1e-15))
assert J.shape==(621,28) and np.isfinite(J).all() and error<1e-5
old_roi=P/'runs/opt_segment5_ellipsoid_20261031_v1/code/roi_objective.py'
assert old_roi.read_bytes()==(R/'code/roi_objective.py').read_bytes()
assert cfg['objective']['gradient_weight']==4.562227340614752e-5
assert cfg['depth_mm']==t['physical_depth_mm']==80.
assert all(q['y_interval_mm']==[-40.,40.] for q in s[:3])
oldcfg=read(P/'runs/opt_segment5_ellipsoid_20261031_v1/results/endpoint_cold/case3d.json')
def solid_volume(q):
    p=np.array(q['vertices_mm']);return .5*abs(np.sum(p[:,0]*np.roll(p[:,1],-1)-p[:,1]*np.roll(p[:,0],-1)))*np.ptp(q['y_interval_mm'])
volume_rows=[]
for a,b in zip(oldcfg['layout']['solids'],s):
    assert a['name']==b['name'] and np.allclose(a['vertices_mm'],b['vertices_mm'],rtol=0,atol=1e-12)
    ratio=solid_volume(b)/solid_volume(a)
    assert abs(ratio-(80/60 if a['name'] in ('steel','mag_left','mag_right') else 76/56))<1e-12
    volume_rows.append(dict(name=b['name'],old_mm3=solid_volume(a),new_mm3=solid_volume(b),ratio=ratio))
assert cfg['magnets']==oldcfg['magnets']
assert cfg['ROI']==oldcfg['ROI']
assert cfg['layout']['minimum_inner_clearance_mm']==oldcfg['layout']['minimum_inner_clearance_mm']
report=dict(passed=True,magnet_count=92,inner_magnets=90,variables=28,solid_count=93,prism_gap_checks=4275,
            constraint_count=621,constraint_directional_derivative_error=error,
            initial_minimum_gap_mm=cfg['layout']['minimum_inner_clearance_mm'],geometry_guard=cfg['geometry_guard'],
            segment_lengths_mm=lengths.tolist(),axial_gaps_mm=axial_gaps.tolist(),inner_volume_mm3=volume,
            initial_angle_mapping='same 28 angles from 60 mm final',solid_volume_comparison=volume_rows,all_solid_depths_and_magnetizations_checked=True,
            original_bounds_preserved=True,objective_implementation_byte_identical=True,weight_recalibrated=False,new_solves=0)
(R/'validation/static_geometry.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
