"""Read-only geometry/units/mapping checks; no mesh, solve or optimization."""
import argparse,copy,hashlib,importlib.util,json,sys
from pathlib import Path
import numpy as np
p=argparse.ArgumentParser();p.add_argument('--name',required=True);a=p.parse_args()
P=Path(__file__).resolve().parents[1];R=P/'runs'/a.name;old=P/'runs/opt_segment5_depth80_z40_20261031_v1'
sys.path.insert(0,str(R/'code'))
from design3d import build,geometry,slab_geometry,constraints,constraint_jac
from roi_objective import roi_points,values_and_derivative
read=lambda p:json.loads(p.read_text())
t=read(R/'config/geometry_template.json');ot=read(old/'config/geometry_template.json');s=read(R/'config/experiment.json');ospec=read(old/'config/experiment.json');x=np.array(s['initial_x_rad'])
assert s['initial_x_rad']==read(old/'results/selected_candidate.json')['angles_rad']
assert s['angle_bounds_rad']==ospec['angle_bounds_rad'] and s['mean_floor_T']==.028
assert t['ROI']==ot['ROI'] and t['optimization_objective']==ot['optimization_objective']
ids=np.flatnonzero(np.array(t['geometry_mm']['inner_sizes_mm'])==3).tolist();assert ids==[2,3,8,9,14,15]
delta=np.array(t['geometry_mm']['inner_centers_xz_mm'])-np.array(ot['geometry_mm']['inner_centers_xz_mm'])
expected=np.zeros((18,2));expected[ids,1]=2.;np.testing.assert_array_equal(delta,expected)
c=build(t,x);depth,length,slabs=slab_geometry(t)
assert len(c['magnets'])==92 and len(c['layout']['solids'])==93 and len(c['segment_variables'])==90
# With identical angles the position change is exactly a vertex translation.
unshifted=copy.deepcopy(t);unshifted['geometry_mm']['inner_centers_xz_mm']=ot['geometry_mm']['inner_centers_xz_mm']
before=build(unshifted,x);changed=0
for q,b in zip(c['layout']['solids'],before['layout']['solids']):
 v=np.array(q['vertices_mm'])-b['vertices_mm'];shift=np.array([0,2]) if q.get('parent_index') in ids else np.zeros(2)
 np.testing.assert_allclose(v,np.tile(shift,(len(v),1)),atol=1e-12,rtol=0)
 if q.get('parent_index') in ids:changed+=1
 assert q['y_interval_mm']==b['y_interval_mm']
assert changed==30 and c['magnets']==before['magnets']
intervals=sorted(slabs.values());assert intervals[0][0]==-depth/2 and intervals[-1][1]==depth/2
np.testing.assert_allclose([b-a for a,b in intervals],length,atol=1e-12,rtol=0)
np.testing.assert_allclose([intervals[i+1][0]-intervals[i][1] for i in range(4)],1.,atol=1e-12,rtol=0)
for q in c['layout']['solids'][:3]:assert q['y_interval_mm']==[-depth/2,depth/2]
for name,v in c['segment_variables'].items():
 assert v['center_xz_mm']==t['geometry_mm']['inner_centers_xz_mm'][v['parent_index']]
 j=v['variable'];sgn=v['sign'];br=np.array(c['magnets'][name]['Br_xyz_T'])
 np.testing.assert_allclose(br/np.linalg.norm(br),[np.cos(sgn*x[j]),0,np.sin(sgn*x[j])],atol=1e-14)
gaps=c['layout']['gaps'];minimum=min(gaps,key=lambda q:q['distance_mm']);assert minimum['distance_mm']>=.5-1e-8
assert c['geometry_guard']['outer_remaining_thickness_mm']>=3
assert np.min(x-np.array(s['angle_bounds_rad'])[:,0])>=0 and np.min(np.array(s['angle_bounds_rad'])[:,1]-x)>=0
pts,w=roi_points(c);center=w@pts/w.sum();np.testing.assert_allclose(center,[0,0,40],atol=1e-10,rtol=0)
assert abs(w.sum()/(4*np.pi/3*7.5*5*1.5)-1)<1e-12
direction=np.random.default_rng(2603).normal(size=28);direction/=np.linalg.norm(direction);h=1e-5
fd=(constraints(t,x+h*direction)-constraints(t,x-h*direction))/(2*h)
exact=constraint_jac(t,x)@direction;error=float(np.linalg.norm(fd-exact)/np.linalg.norm(exact));assert error<1e-6
# Same diagnostic binary, same threshold: no new compiler or numerical fix.
for name in ('gpu_coarse.cpp','gpu_coarse.py','libgpu_coarse.so','roi_objective.py'):
 assert hashlib.sha256((R/'code'/name).read_bytes()).digest()==hashlib.sha256((old/'code'/name).read_bytes()).digest()
report=dict(passed=True,depth_mm=depth,segment_length_mm=length,shifted_parent_ids_0based=ids,moved_prisms=changed,
 original_angles_unmodified=True,other_centers_unchanged=True,all_angle_mapping_and_Br_checked=True,
 minimum_gap=minimum,yoke_remaining_mm=c['geometry_guard']['outer_remaining_thickness_mm'],
 full_prism_distances_checked=len(gaps),constraint_jacobian_relative_error=error,ROI_center_mm=center.tolist(),
 inner_volume_mm3=354*(depth-4),outer_volume_mm3=800*depth,diagnostics_and_objective_code_identical=True,
 prior_diagnostic_regression='runs/opt_segment5_depth80_z40_20261031_v1/validation/ROI_and_diagnostics_preflight.json')
(R/'validation/geometry_static.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
