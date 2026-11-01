import ast,hashlib,json,sys
from pathlib import Path
import numpy as np
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_depth62_z36_20261101_v2'
sys.path.insert(0,str(R/'code'))
from design3d import build,valid,constraints,constraint_jac,connection_tetrahedra,yoke_polygon,LO,HI
read=lambda p:json.loads(p.read_text())
t=read(R/'config/geometry_template.json');spec=read(R/'config/experiment.json');x=np.array(spec['initial_x_rad'])
c=build(t,x);old=read(P/'runs/opt_shift3mm_depth60_z36_20261101_v1/results/endpoint_cold/case3d.json')
assert len(c['magnets'])==96 and len(c['angles_rad'])==30 and len(c['layout']['solids'])==97
assert valid(t,x) and c['layout']['minimum_gap_is_exact'] and len(c['layout']['gaps'])==4650
assert c['ROI']['center_xyz_mm']==[0,0,36] and c['ROI']['full_dimensions_xyz_mm']==[15,10,3]
assert c['objective']==old['objective'] and c['steel']==old['steel'] and c['mur']==old['mur']
for name,v in c['magnets'].items():
 oldname='mag_'+c['outer_variables'][name]['side'] if name in c['outer_variables'] else name
 np.testing.assert_allclose(v['Br_xyz_T'],old['magnets'][oldname]['Br_xyz_T'],rtol=0,atol=1e-14)
for s in c['layout']['solids'][1:7]:
 poly=np.array(s['vertices_mm']);np.testing.assert_allclose(np.linalg.norm(poly-np.roll(poly,1,axis=0),axis=1),20,rtol=0,atol=1e-12)
 assert s['y_interval_mm'][1]-s['y_interval_mm'][0]==20
extreme=[]
for a in (LO,HI):
 for b in (LO,HI):
  p=dict(y_mm=-11.,vertices_mm=yoke_polygon(a).tolist());q=dict(y_mm=-10.,vertices_mm=yoke_polygon(b).tolist())
  v,tets=connection_tetrahedra(p,q);d=np.linalg.det(v[tets][:,1:]-v[tets][:,:1]);assert min(abs(d))>1
  base,_=connection_tetrahedra(dict(y_mm=-11.,vertices_mm=yoke_polygon(x[27]).tolist()),dict(y_mm=-10.,vertices_mm=yoke_polygon(x[27]).tolist()))
  d0=np.linalg.det(base[tets][:,1:]-base[tets][:,:1]);assert min(d/d0)>0
  extreme.append(dict(angles_rad=[a,b],minimum_relative_tet_jacobian=float(min(d/d0))))
jac=constraint_jac(t,x);d=np.random.default_rng(62).normal(size=30);d/=np.linalg.norm(d);h=2e-6
fd=(constraints(t,x+h*d)-constraints(t,x-h*d))/(2*h);err=float(np.linalg.norm(jac@d-fd)/np.linalg.norm(fd));assert err<1e-5
for f in (R/'code').glob('*.py'):ast.parse(f.read_text(encoding='utf8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
critical=['accelerated_solver.py','setup_runtime.py','gpu_search.py','gpu_assembly.py','gpu_assembly_ext.so','gpu_coarse.py','libgpu_coarse.so','gpu_resident_csr.so','roi_objective.py','material_inverse.py','adjoint_runtime.py']
assert all(sha(R/'code'/f)==sha(P/'runs/opt_shift3mm_depth60_z36_20261101_v1/code'/f) for f in critical)
report=dict(passed=True,depth_mm=62,variables=30,magnet_count=96,minimum_gap_mm=c['layout']['minimum_inner_clearance_mm'],
 full_noncontact_pairs=4650,minimum_gap_is_exact=True,inner_yoke_distance_certificate='z(yoke)<=0; inner lowest possible vertex>=1.964466mm; inactive lower bound',
 yoke_connected_base_mm=c['geometry_guard']['outer_remaining_thickness_mm'],transition_extreme_checks=extreme,constraint_jacobian_relative_error=err,
 source_ROI_material_objective_unchanged=True,critical_solver_sources_unchanged=critical,initial_angle_repair=False,
 one_solid_yoke_no_material_gap=True,manufacturability_certified=False)
(R/'validation/geometry_static.json').write_text(json.dumps(report,indent=2)+'\n')
(R/'config/case3d.json').write_text(json.dumps(c,indent=2)+'\n')
(R/'validation/code_manifest.json').write_text(json.dumps({p.relative_to(R).as_posix():sha(p) for p in (R/'code').iterdir() if p.is_file()},indent=2)+'\n')
print(json.dumps(report))
