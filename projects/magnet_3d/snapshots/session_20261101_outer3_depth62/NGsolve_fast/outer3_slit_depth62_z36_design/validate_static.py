"""Static configuration, slit bounds, symmetry, motion and provenance checks."""
import ast,hashlib,json,sys
from pathlib import Path
import numpy as np
P=Path(__file__).resolve().parents[1];R=P/'runs/opt_outer3_slit_depth62_z36_20261101_v1'
sys.path.insert(0,str(R/'code'))
from design3d import build,valid,constraints,constraint_jac,slit_steel_displacement,LO,HI
read=lambda p:json.loads(p.read_text(encoding='utf8'))
write=lambda p,v:p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
t=read(R/'config/geometry_template.json');spec=read(R/'config/experiment.json');x=np.array(spec['initial_x_rad'])
c=build(t,x);old=P/'runs/opt_outer3_depth62_z36_20261101_v2'
base=read(old/'config/case3d.json')
assert c['magnets']==base['magnets'] and c['ROI']==base['ROI'] and c['objective']==base['objective']
assert c['steel']==base['steel'] and c['mur']==base['mur'] and len(c['magnets'])==96
assert x.tolist()==read(old/'validation/initial_mapping.json')['initial_angles_rad']
assert spec['angle_bounds_rad']==read(old/'config/experiment.json')['angle_bounds_rad']
assert c['layout']['minimum_inner_clearance_mm']==base['layout']['minimum_inner_clearance_mm']
assert c['geometry_guard']['slit_bottom_thickness_mm']==3.
errors=[];symmetry=[]
for alpha in ([LO,LO,LO],[HI,HI,HI],[LO,HI,LO],[HI,LO,HI],x[27:].tolist()):
 xx=x.copy();xx[27:]=alpha;cc=build(t,xx)
 assert cc['geometry_guard']['outer_remaining_thickness_mm']>=3.-1e-12
 # Pure central/bottom points valid for every allowed angle and gap.
 pts=np.array([[a,y,z] for y in (-30,-10.5,0,10.5,30) for a,z in ((0,-3),(10,-8),(30,-10),(40,-12))])*.001
 for j in (27,28,29):
  d=np.eye(30)[j];h=1e-6
  exact=slit_steel_displacement(xx,pts,direction=d)
  fd=(slit_steel_displacement(xx,pts,target=xx+h*d)-slit_steel_displacement(xx,pts,target=xx-h*d))/(2*h)
  err=float(np.max(abs(exact-fd)));assert err<1e-10;errors.append(err)
  reflected=pts.copy();reflected[:,0]*=-1
  mirrored=slit_steel_displacement(xx,reflected,direction=d);mirrored[:,0]*=-1
  error=float(np.max(abs(exact-mirrored)));assert error<1e-14;symmetry.append(error)
v=np.random.default_rng(62).normal(size=30);v/=np.linalg.norm(v);h=2e-6
jac=constraint_jac(t,x);fd=(constraints(t,x+h*v)-constraints(t,x-h*v))/(2*h)
jerr=float(np.linalg.norm(jac@v-fd)/np.linalg.norm(fd));assert jerr<1e-5
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
critical=['accelerated_solver.py','setup_runtime.py','gpu_search.py','gpu_assembly.py','gpu_assembly_ext.so','gpu_coarse.py','libgpu_coarse.so','gpu_resident_csr.so','roi_objective.py','material_inverse.py','adjoint_runtime.py']
assert all(sha(R/'code'/f)==sha(old/'code'/f) for f in critical)
for root in (R/'code',Path(__file__).parent):
 for p in root.glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
write(R/'config/case3d.json',c)
write(R/'validation/geometry_static.json',dict(passed=True,variables=30,magnet_count=96,initial_angles_unchanged=True,
 minimum_gap_mm=c['layout']['minimum_inner_clearance_mm'],slit=t['slit'],source_ROI_material_objective_unchanged=True,
 constraint_jacobian_relative_error=jerr,motion_FD_max_absolute_error_m=max(errors),motion_mirror_error_m=max(symmetry),
 critical_solver_sources_unchanged=critical,manufacturability_certified=False,new_field_solves=0))
write(R/'validation/code_manifest.json',{p.relative_to(R).as_posix():sha(p) for p in (R/'code').iterdir() if p.is_file()})
print(json.dumps(dict(passed=True,new_field_solves=0,initial_minimum_gap_mm=c['layout']['minimum_inner_clearance_mm'],
 initial_yoke_volume_mm3=c['layout']['yoke_volume_mm3'],initial_slit_inner_x_mm=c['layout']['solids'][0]['profiles_mm'][0]['vertices_mm'][3][0])))
