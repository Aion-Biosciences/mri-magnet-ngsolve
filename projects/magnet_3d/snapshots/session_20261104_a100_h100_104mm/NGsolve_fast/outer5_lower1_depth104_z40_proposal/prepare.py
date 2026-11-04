"""Prepare a geometry-only proposal through manage.prepare; no solve or SSH."""
import ast,hashlib,json,shutil,sys
from pathlib import Path
from datetime import datetime,timezone
P=Path(__file__).resolve().parents[1];D=Path(__file__).parent
NAME='proposal_outer5_lower1_depth104_z40_20261103_v1';R=P/'runs'/NAME
S=P/'runs/opt_outer2_lower1_depth62_z40_20261102_v1'
read=lambda p:json.loads(p.read_text(encoding='utf8'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
assert not R.exists()
sources=[S/'code'/n for n in ('design3d.py','design3d_full30.py','geometry3d.py','outer_geometry.py','case_spec.py','roi_objective.py')]+list((S/'config').glob('*.json'))
before={str(p.relative_to(P)):sha(p) for p in sources}
sys.path.insert(0,str(P/'tools'));import manage
manage.prepare(NAME,'local')
for name in ('geometry3d.py','outer_geometry.py','case_spec.py','roi_objective.py'):
 shutil.copyfile(S/'code'/name,R/'code'/name)
v=(S/'code/design3d_full30.py').read_text(encoding='utf8')
v=v.replace('Inner27 + independent front/center/back outer3','Inner27 + five physical outer angles (32 before symmetry reduction)')
v=v.replace("OUTER_NAMES=('front','center','back')", "OUTER_NAMES=('front_outer','front_near','center','back_near','back_outer')")
v=v.replace("OUTER_INTERVALS=((-31.,-11.),(-10.,10.),(11.,31.))", "OUTER_INTERVALS=((-52.,-32.),(-31.,-11.),(-10.,10.),(11.,31.),(32.,52.))\nSLIT_INTERVALS=tuple((a[1],b[0]) for a,b in zip(OUTER_INTERVALS[:-1],OUTER_INTERVALS[1:]))")
v=v.replace("assert template['physical_depth_mm']==62.","assert template['physical_depth_mm']==104.")
v=v.replace("return 62.,11.2,{n:(round(-31+i*12.7,10),round(-31+i*12.7+11.2,10)) for i,n in enumerate(names)}", "return 104.,19.6,{n:(round(-52+i*21.1,10),round(-52+i*21.1+19.6,10)) for i,n in enumerate(names)}")
a=v.index('def outer_weights(y):');b=v.index('\ndef yoke_profile_at',a)
v=v[:a]+'''def outer_weights(y):
    y=np.asarray(y,float);w=np.zeros((len(y),len(OUTER_INTERVALS)))
    for k,(lo,hi) in enumerate(OUTER_INTERVALS):
        mask=(y>=lo)&(y<=hi)
        if k==0:mask|=y<lo
        if k==len(OUTER_INTERVALS)-1:mask|=y>hi
        w[mask,k]=1.
    for k,(lo,hi) in enumerate(SLIT_INTERVALS):
        mask=(y>lo)&(y<hi);w[mask,k]=(hi-y[mask])/(hi-lo);w[mask,k+1]=(y[mask]-lo)/(hi-lo)
    assert np.max(abs(w.sum(axis=1)-1))<1e-10
    return w
''' +v[b:]
v=v.replace('x[27:30]','x[27:32]').replace('x.shape==(30,)','x.shape==(32,)').replace('len(x)==30','len(x)==32')
v=v.replace('math.degrees(x[28])','math.degrees(x[29])').replace("vertices_mm=profiles[2]['vertices_mm'],y_interval_mm=[-31.,31.]", "vertices_mm=profiles[4]['vertices_mm'],y_interval_mm=[-52.,52.]")
v=v.replace('slit_y_intervals_mm=[[-11.,-10.],[10.,11.]]','slit_y_intervals_mm=[list(q) for q in SLIT_INTERVALS]')
v=v.replace('outer=s[1:7];inner=s[7:]','outer=s[1:11];inner=s[11:]').replace('s[7:]','s[11:]')
v=v.replace('for k,inside in enumerate((y<=-11+1e-8,(y>=-10-1e-8)&(y<=10+1e-8),y>=11-1e-8)):', 'for k,(lo,hi) in enumerate(OUTER_INTERVALS):\n        inside=(y>=lo-1e-8)&(y<=hi+1e-8)')
v=v.replace('axial_total_length_mm=62.,segment_length_mm=11.2','axial_total_length_mm=104.,segment_length_mm=19.6').replace("depth_mm=62.,","depth_mm=104.,")
v=v.replace('rigorous distance lower bound >=1.96mm','rigorous distance lower bound >=0.964mm')
v=v.replace("ROI_definition='uniform volume ellipsoid15x10x3 at z36'", "ROI_definition='uniform volume ellipsoid15x10x3 at z'+str(template['ROI']['center_xyz_mm'][2])")
ast.parse(v);(R/'code/design3d_full32.py').write_text(v,encoding='utf8')
v=(S/'code/design3d.py').read_text(encoding='utf8')
v=v.replace('29 independent angles: inner27, outer front/back shared,outer center.','30 independent angles: inner27, outer end pair, near pair, center.')
v=v.replace('full30','full32').replace('FULL_TO_REDUCED=np.array(list(range(29))+[27]);E=np.eye(29)[FULL_TO_REDUCED]', 'FULL_TO_REDUCED=np.array(list(range(27))+[27,28,29,28,27]);E=np.eye(30)[FULL_TO_REDUCED]')
v=v.replace('x.shape==(29,)','x.shape==(30,)').replace('len(x)==29','len(x)==30').replace('physical_angles_30_rad','physical_angles_32_rad')
v=v.replace('variables=29,physical_variables=30','variables=30,physical_variables=32')
v=v.replace('outer_front_back_shared=True','outer_front_back_shared=True,outer_groups=["end_pair","near_pair","center"]')
ast.parse(v);(R/'code/design3d.py').write_text(v,encoding='utf8')
t=read(S/'config/geometry_template.json');s=read(S/'config/experiment.json')
t.update(status='PROPOSAL_GEOMETRY_ONLY_AWAITING_USER_IMAGE_REVIEW',physical_depth_mm=104.)
t['angles']['independent_variables']=30
t['segmentation'].update(inner_length_mm=19.6,outer_count_per_side=5,outer_angle_groups=['end_pair','near_pair','center'])
t['slit']['y_intervals_mm']=[[-32,-31],[-11,-10],[10,11],[31,32]]
t['depth_note']='All solids span y=-52..52mm; inner 5x19.6+4x1.5; outer each side 5x20+4x1; volume ellipsoid ROI unchanged'
t['outer_angle_reduction'].update(variables=['end_pair','near_pair','center'],physical_layer_to_variable=[27,28,29,28,27])
t['outer_angle'].pop('initial_degrees_front_center_back',None)
t['outer_angle']['initial_degrees_front_to_back']=[13.392341459150723]*5
t['outer_angle']['actual_deg_note']='Initial proposal; outer end pair / near pair / center all 13.392341459150723deg'
t['initialization']['change']='Original inner27 preserved; original outer angle cloned into end-pair, near-pair, center variables'
t['execution']={k:False for k in t['execution']};t['execution'].update(geometry_only_authorized=True,user_image_review_pending=True)
s.update(depth_mm=104.,physical_depth_mm=104.,variable_count=30,magnet_count=100,
 initial_x_rad=s['initial_x_rad'][:27]+[s['initial_x_rad'][27]]*3,
 angle_bounds_rad=s['angle_bounds_rad'][:27]+[s['angle_bounds_rad'][27]]*3,
 initial_J=None,initial_mean_mT=None,optimization_authorized=False,initial_field_reused_without_resolve=False,
 worker_threads=1,maximum_concurrent_workers=1,BLAS_threads=1,
 initial_mapping='Original inner27; outer alpha duplicated into end pair, near pair and center. No previous final adopted angles used.',
 changed_physics=['Outer 3x20 to 5x20 per side; depth62 to104; inner5x11.2 to5x19.6; all existing gaps retained'],
 inherited_physics=['Lower row -1mm; ROI xyz15x10x3 centered0,0,40; same materials, lambda, bounds, gaps, residual tolerances'],
 calculation_host='129.213.22.169 (authentication and environment unverified)',
 run_stage='proposal_geometry_only',solver_execution_blocked_pending_user_image_review=True)
write(R/'config/geometry_template.json',t);write(R/'config/experiment.json',s)
(R/'code/run_optimize.py').write_text("raise RuntimeError('Geometry-only proposal: user image review, server setup and numerical validation are required before optimization')\n")
write(R/'validation/source_before.json',before)
write(R/'validation/initial_mapping.json',dict(source_run=S.name,initial_angles_rad=s['initial_x_rad'],physical_outer_to_reduced=[27,28,29,28,27],initial_outer_deg=[13.392341459150723]*3,new_field_solves=0))
for p in sources:assert sha(p)==before[str(p.relative_to(P))]
write(R/'proposal_status.json',dict(utc=datetime.now(timezone.utc).isoformat(),stage='geometry_prepared',new_field_solves=0,optimization_started=False,SSH_login=False,source_unchanged=True))
print(json.dumps(dict(run=str(R),variables=30,magnets=100,solves=0)))
