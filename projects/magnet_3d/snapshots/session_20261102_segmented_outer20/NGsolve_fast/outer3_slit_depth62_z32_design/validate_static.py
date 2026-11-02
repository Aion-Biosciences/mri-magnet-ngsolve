"""Check only the authorized ROI change, exact source hashes and angle bounds."""
import ast,hashlib,json,sys
from pathlib import Path
import numpy as np
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_slit_depth62_z32_20261102_v1';S=P/'runs/opt_outer3_slit_depth62_z36_20261101_v1'
sys.path.insert(0,str(R/'code'))
from design3d import build,valid,constraints,constraint_jac
from roi_objective import roi_points
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,v:p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
t=read(R/'config/geometry_template.json');s=read(R/'config/experiment.json');old=read(S/'config/experiment.json')
x=np.array(s['initial_x_rad']);c=build(t,x);b=build(read(S/'config/geometry_template.json'),x)
assert s['initial_x_rad']==old['initial_x_rad']==read(R/'validation/initial_mapping.json')['initial_angles_rad']
assert s['angle_bounds_rad']==old['angle_bounds_rad'] and np.all(x[27:]==x[27])
assert len(x)==30 and len(c['magnets'])==96 and valid(t,x)
assert c['ROI']['center_xyz_mm']==[0,0,32] and c['ROI']['full_dimensions_xyz_mm']==[15,10,3]
assert c['depth_mm']==62 and c['geometry_guard']['slit_bottom_thickness_mm']==3
assert c['air_partition_policy']=='original'
assert c['objective']['gradient_weight']==4.562227340614752e-5
diffs=[]
def diff(a,b,path=''):
 if isinstance(a,dict) and isinstance(b,dict):
  assert set(a)==set(b),path
  for k in a:diff(a[k],b[k],path+'/'+k)
 elif isinstance(a,list) and isinstance(b,list):
  assert len(a)==len(b),path
  for i,(aa,bb) in enumerate(zip(a,b)):diff(aa,bb,path+'/'+str(i))
 elif a!=b:diffs.append(dict(path=path,old=a,new=b))
diff(b,c)
assert diffs and all(q['path'].startswith('/ROI/') for q in diffs),diffs
pts,w=roi_points(c);q=(pts-np.array([0,0,32]))/np.array([7.5,5,1.5])
assert np.max(np.sum(q*q,axis=1))<=1+1e-12 and w.min()>0
assert np.linalg.norm(np.average(pts,axis=0,weights=w)-[0,0,32])<1e-10
v=np.random.default_rng(62).normal(size=30);v/=np.linalg.norm(v);h=2e-6
j=constraint_jac(t,x);fd=(constraints(t,x+h*v)-constraints(t,x-h*v))/(2*h)
err=float(np.linalg.norm(j@v-fd)/np.linalg.norm(fd));assert err<1e-5
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
manifest=read(R/'validation/code_manifest.json')
assert all(sha(R/n)==h for n,h in manifest.items())
assert all(sha(R/n)==sha(S/n) for n in manifest if n!='code/run_optimize.py')
for f in Path(__file__).parent.glob('*.py'):ast.parse(f.read_text(encoding='utf8'))
write(R/'config/case3d.json',c)
out=dict(passed=True,variables=30,magnet_count=96,initial_angles_unchanged=True,prior_trial12_not_used=True,
 changed_config_values=diffs,minimum_gap_mm=c['layout']['minimum_inner_clearance_mm'],
 slit=t['slit'],constraint_jacobian_relative_error=err,source_ROI_material_objective_unchanged=False,
 materials_geometry_objective_formula_and_weight_unchanged=True,ROI_points=len(pts),ROI_center=[0,0,32],
 source_code_identical_except_entrypoint=True,new_field_solves=0,manufacturability_certified=False)
write(R/'validation/geometry_static.json',out);print(json.dumps(out))
