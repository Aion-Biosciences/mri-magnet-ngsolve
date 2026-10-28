"""Lightweight input/code consistency checks; no FEM and no gradient FD."""
from pathlib import Path
import ast,sys,json,hashlib,math,datetime,types
import numpy as np
R=Path(__file__).resolve().parent;W=R.parent;S=W/'A80_yoke13_3Dopt_depth60_80_20261027'
sys.path.insert(0,str(R/'code'))
from outer_geometry import derive,physical,LO,HI
from case_spec import layout
from roi_objective import analyze
from roi_domain import material_coverage
report={};spec=json.loads((R/'config/experiment.json').read_text())
tree=ast.parse((R/'code/run_depth.py').read_text())
cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Search')
function=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='config')
ns={'np':np,'math':math,'derive':derive,'physical':physical,'layout':layout}
exec(compile(ast.Module(body=[function],type_ignores=[]),'config_only','exec'),ns)
for depth in [60,80]:
 s=types.SimpleNamespace(depth=depth,spec=spec,cfg=json.loads((R/'config/geometry_template.json').read_text()),x0=np.array(spec['initial_x_rad_by_depth'][str(depth)]))
 try:
  actual=ns['config'](s,s.x0);old=json.loads((S/f'depth{depth}/final_checks/config/case3d.json').read_text())
  assert actual['ROI']['center_mm']==[0.,25.] and actual['ROI']['width_mm']==15 and actual['ROI']['thickness_mm']==3
  assert actual['ROI']['slope_weight']==.4 and actual['mean_field_lower_bound_T'] is None
  assert actual['steel']==old['steel'] and actual['mur']==old['mur']
  error=0.
  for a,b in zip(actual['layout']['solids'],old['layout']['solids']):
   assert a['name']==b['name'];error=max(error,float(np.max(abs(np.array(a['vertices_mm'])-np.array(b['vertices_mm'])))))
  br_error=max(float(np.max(abs(np.array(actual['magnets'][n]['Br_xyz_T'])-np.array(old['magnets'][n]['Br_xyz_T'])))) for n in actual['magnets'])
  assert error<1e-10 and br_error<1e-12
  for alpha in np.linspace(LO,HI,31):derive(s.cfg,math.degrees(alpha),np.rad2deg(physical(s.x0)).tolist())
  (R/f'config/initial_depth{depth}.json').write_text(json.dumps(actual,indent=2))
  report[str(depth)]={'max_geometry_difference_from_own_previous_final_mm':error,'max_remanence_difference_T':br_error,
   'initial_reduced_angles_deg':np.rad2deg(s.x0).tolist(),'minimum_initial_gap_mm':actual['layout']['minimum_inner_clearance_mm'],
   'outer_angle_bounds_checked_deg':[7.,math.degrees(HI)],'outer_thickness_mm':13-20*math.sin(s.x0[3]),'whole_width_mm':80+20*math.sin(s.x0[3]),
   'ROI_center_mm':actual['ROI']['center_mm'],'initial_field_evaluated':False}
 finally:pass
# Execute only the pure quadrature function extracted from the solver AST.
tree=ast.parse((R/'code/forward3d.py').read_text());function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='rings')
ns={'np':np};exec(compile(ast.Module(body=[function],type_ignores=[]),'rings_only','exec'),ns)
p,w=ns['rings']();assert np.allclose(w@p,[0.,0.,25.]) and abs(w.sum()-1)<1e-14
assert p[:,2].min()>23.5 and p[:,2].max()<26.5
testfield=np.zeros_like(p);testfield[:,0]=.05+.1*p[:,0]*.001-.6*(p[:,2]-25)*.001
m=analyze(testfield,w,p);assert abs(m['mean_mT']-50)<1e-10 and abs(m['gz_T_m']+.6)<1e-12 and abs(m['gx_T_m']-.1)<1e-12
assert m['residual_RMS_ppm']<1e-7
scan_coverage={}
for depth in [60,80]:
 cfg=json.loads((R/f'config/initial_depth{depth}.json').read_text());rows=[]
 assert material_coverage(p,w,cfg['layout'])['ROI_entirely_air_at_quadrature']
 for z in range(10,41):
  pp,ww=ns['rings'](z=float(z));coverage=material_coverage(pp,ww,cfg['layout'])
  if coverage['nonair_area_weight_fraction']>0:rows.append({'z_mm':z,**coverage})
 scan_coverage[str(depth)]=rows
purecode={n:hashlib.sha256((R/'code'/n).read_bytes()).hexdigest()==hashlib.sha256((S/'code'/n).read_bytes()).hexdigest() for n in ['material_inverse.py','outer_geometry.py']}
assert all(purecode.values())
assert (R/'inputs_2d/material_law.py').read_bytes()==(S/'inputs_2d/material_law.py').read_bytes()
originals=json.loads((R/'source/originals_sha256.json').read_text());assert all(hashlib.sha256((W/n).read_bytes()).hexdigest()==h for n,h in originals.items())
syntax=0
for f in R.rglob('*.py'):ast.parse(f.read_text(encoding='utf8'),filename=str(f));syntax+=1
report={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'cases':report,'syntax_checked_files':syntax,
 'originals_SHA256_unchanged':True,'material_and_geometry_law_unchanged':purecode,'quadrature_center_mm':(w@p).tolist(),
 'analytic_affine_objective_smoke_test_passed':True,'FEM_solve_started':False,'new_gradient_FD_diagnostic':False,
 'resource_budget':{'max_FEM_workers':5,'threads_per_worker':16,'max_NGS_threads':80,'BLAS_threads':1},
 'height_scan_initial_design_material_intersections':scan_coverage,
 'remote_gate':'Authenticated AWS state check/login pending; no EC2 start request sent'}
(R/'validation/local_preflight.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
