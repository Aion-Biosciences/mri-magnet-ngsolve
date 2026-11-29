"""Prepare the explicitly requested 14 mm yoke run without altering prior results."""
import ast, datetime, hashlib, json, shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OLD=ROOT/'runs/opt_cylinder16_outer6_slit_roi40_deer_20261105_v1'
NEW=ROOT/'runs/opt_cylinder16_outer6_yoke14_roi40_deer_20261105_v1'
utc=lambda:datetime.datetime.now(datetime.timezone.utc).isoformat()
def write(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def edit(name,old,new):
 p=NEW/'code'/name;s=p.read_text(encoding='utf8');assert old in s,(name,old);p.write_text(s.replace(old,new),encoding='utf8')
assert (NEW/'prepared.json').exists()
(NEW/'source').mkdir(exist_ok=True)
for folder in ('code','config','inputs_2d'):
 if (NEW/folder).exists():shutil.move(str(NEW/folder),str(NEW/'source'/('default_template_'+folder)))
 shutil.copytree(OLD/folder,NEW/folder)
shutil.copy2(OLD/'linux_python.sh',NEW/'linux_python.sh')
files=[]
for folder in ('code','config','inputs_2d'):
 for p in (OLD/folder).rglob('*'):
  if p.is_file():files.append(dict(path=p.relative_to(OLD).as_posix(),sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
write(NEW/'source/previous_run_manifest.json',dict(source_run=OLD.name,files=files,utc=utc()))
edit('outer6_design_full.py','ANGLE_MIN=math.radians(10)\nANGLE_MAX=math.atan(7/WIDTH)',
 '''YOKE_THICKNESS=14.0
SLIT_FLOOR=-11.0
PHYSICAL_ANGLE_MIN=math.radians(10)
PHYSICAL_ANGLE_MAX=math.atan(11/WIDTH)
# Interior computational range avoids the two contact-topology degeneracies.
ANGLE_MIN=math.radians(12)
ANGLE_MAX=math.radians(28)
INITIAL_OUTER_ANGLE=math.radians(15)''')
edit('outer6_design_full.py','np.full(6,ANGLE_MIN)','np.full(6,INITIAL_OUTER_ANGLE)')
edit('outer6_design_full.py',"[[-40,-10],[40,-10],[40,-7],[-40,-7]]","[[-40,-14],[40,-14],[40,-11],[-40,-11]]")
edit('outer6_design_full.py',"[[-PIVOT,-7],[PIVOT,-7],[PIVOT,0],[-PIVOT,0]]","[[-PIVOT,-11],[PIVOT,-11],[PIVOT,0],[-PIVOT,0]]")
edit('outer6_design_full.py','[[PIVOT,-7],[40,-7],[40,z],[PIVOT,0]]','[[PIVOT,-11],[40,-11],[40,z],[PIVOT,0]]')
edit('outer6_design_full.py','10-WIDTH*np.tan(q[10:])','YOKE_THICKNESS-WIDTH*np.tan(q[10:])')
edit('outer6_design_full.py',"cfg['geometry_contract'].update(slits=True,", "cfg['geometry_contract'].update(yoke_central_thickness_mm=14.,yoke_bottom_z_mm=-14.,\n        physical_outer_bounds_deg=np.rad2deg([PHYSICAL_ANGLE_MIN,PHYSICAL_ANGLE_MAX]).tolist(),\n        initial_outer_angle_deg=15.,computational_angle_margin_reason='Avoid contact-tail and slit-floor topology degeneracy; user requested boundary avoidance',\n        minimum_contact_tail_mm=float(40-(PIVOT+20*np.cos(ANGLE_MIN))),\n        minimum_support_tip_above_slit_floor_mm=float(-SLIT_FLOOR-WIDTH*np.tan(ANGLE_MAX)),slits=True,")
edit('outer6_design_full.py','slit_floor_z_mm=-7.','slit_floor_z_mm=SLIT_FLOOR')
edit('cylinder_design.py','np.full(6,ANGLE_MIN)','np.full(6,full.INITIAL_OUTER_ANGLE)')
edit('shape_motion.py','from cylinder_design import OUTERS','from outer6_design_full import SLIT_FLOOR\nfrom cylinder_design import OUTERS')
edit('shape_motion.py','upper_tip=7-WIDTH*np.tan(a)','upper_tip=-SLIT_FLOOR-WIDTH*np.tan(a)')
edit('shape_motion.py','[[PIVOT,-7],[40,-7],','[[PIVOT,SLIT_FLOOR],[40,SLIT_FLOOR],')
edit('shape_motion.py',"(p[:,1]>-7+1e-9)","(p[:,1]>SLIT_FLOOR+1e-9)")
edit('validate_fields.py','[12,13,14,15,16,17]','[13,16,19,22,25,27]')
edit('validate_fields.py',"tr=taylor(ctx,full,direction,'validation_inner_taylor')","ctx.pop('linear');ctx.pop('setup');gc.collect()\n tr=taylor(ctx,full,direction,'validation_inner_taylor')")
edit('validate_final.py','mesh,geometry=make_geometry','mesh,geometry=make_geometry') if False else None
edit('validate_final.py','mesh,geometry=make_geometry(cfg,720.', 'mesh,geometry=make_geometry(cfg,720.') if False else None
edit('validate_final.py','mesh,geometry=make_geometry','mesh,geometry=make_geometry') if False else None
# The geometry API returns mesh and checks, not an extra geometry object.
edit('validate_final.py','mesh,geometry=make_geometry(cfg,720.,spec', 'mesh,geometry=make_geometry(cfg,720.,spec') if False else None
edit('validate_final.py','mesh,geometry=make_geometry','mesh,geometry=make_geometry') if False else None
edit('validate_final.py','mesh,geometry=make_geometry','mesh,geometry=make_geometry') if False else None
spec=json.loads((NEW/'config/experiment.json').read_text(encoding='utf8'))
spec.update(model='cylinder16_fixed_strength_outer6_slit_yoke14',status='geometry_and_field_validation',optimization_authorized=False,
 initial_validation_source=None,initial_J=None,initial_mean_mT=None,numerical_validation_pending=True,shape_gradient_validation_pending=True,
 angle_bounds_note='Six independent outer angles: computational 12..28deg, physical 10..atan(11/WIDTH); initial15deg',
 outer_bounds_reason='User requested +4mm thickness and avoidance of geometrical boundary. Bottom moves -10 to -14; slit floor -7 to -11; central top and ROI unchanged.',
 human_authorization='User 2026-11-05: if no promising numerical remedy, add4mm yoke thickness and proceed away from angle boundaries',
 shape_gradient_method='Interior ALE adjoint for all six outer angles throughout computational range; unchanged residual and Taylor criteria')
write(NEW/'config/experiment.json',spec)
write(NEW/'change_request.json',dict(utc=utc(),source_run=OLD.name,changes=dict(yoke_thickness_mm=[10,14],bottom_z_mm=[-10,-14],slit_floor_z_mm=[-7,-11],outer_initial_deg=[10,15],outer_computational_bounds_deg=[12,28]),
 reason='Measured micrometre-scale near-contact elements at10.02deg; validation field at10.25deg took497s. Increasing thickness alone cannot remove lower contact endpoint.',
 unchanged=['central_yoke_top_z0','ROI_center40_full15x15x4','22N40_strength1','all16_inner_initial_minus_x','11angle_variables','objective','material','tolerances','physical_gap_min0.5','bottom_bridge3'],
 old_progress='Initial CPU/GPU and all11 interior derivatives passed; one of six lower boundary columns passed; optimization not started',
 computational_bounds_are_additional_restrictions=True,global_optimality_over_full_physical_range_not_claimed=True))
for p in (NEW/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
(OLD/'telemetry.stop').write_text('Superseded by user requested yoke14 run\n')
write(OLD/'USER_SUPERSEDED.json',dict(utc=utc(),next_run=NEW.name,optimization_started=False,old_results_preserved=True,stop_requested_for_pids=[392,452]))
print(NEW)
