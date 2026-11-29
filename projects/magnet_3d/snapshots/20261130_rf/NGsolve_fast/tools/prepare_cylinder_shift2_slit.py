"""Prepare the requested ROI36/up2/slit independent-angle run; no solver."""
from pathlib import Path
import datetime,hashlib,json,shutil,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'runs/opt_cylinder16_outer1_noslit_yoke14_roi40_deer_20261105_v1'
NAME='opt_cylinder16_shift2_outer6_slit_yoke14_roi36_deer_20261105_v1'
DST=ROOT/'runs'/NAME
if DST.exists():
    assert '--resume-prepared' in sys.argv and (DST/'prepared.json').exists()
    assert not (DST/'change_request.json').exists() and not (DST/'source/default_template_code').exists()
else:
    subprocess.run([sys.executable,'-B',str(ROOT/'tools/manage.py'),'prepare','--name',NAME,'--profile','local'],check=True)
(DST/'source').mkdir(exist_ok=True)
for folder in ('code','config','inputs_2d'):
    old=(DST/folder).resolve();new=(DST/'source'/('default_template_'+folder)).resolve()
    assert old.is_relative_to(DST.resolve()) and new.is_relative_to(DST.resolve())
    shutil.move(str(old),str(new));shutil.copytree(SRC/folder,DST/folder,ignore=shutil.ignore_patterns('__pycache__'))
shutil.copy2(SRC/'linux_python.sh',DST/'linux_python.sh')
manifest={p.relative_to(SRC).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for folder in ('code','config','inputs_2d') for p in (SRC/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts}
(DST/'source/previous_run_manifest.json').write_text(json.dumps(dict(source_run=SRC.name,files=manifest),indent=2)+'\n')
read=lambda p:json.loads(p.read_text(encoding='utf8'))
spec=read(DST/'config/experiment.json')
spec.update(model='cylinder16_up2_outer6_slit_yoke14_roi36',variable_count=11,outer_angle_group_indices=list(range(5,11)),
 status='geometry_and_field_validation',optimization_authorized=False,numerical_validation_pending=True,shape_gradient_validation_pending=True,
 initial_J=None,initial_mean_mT=None,initial_validation_source=None,
 human_authorization='2026-11-05 user requested ROI36, all16 inner cylinders +z2mm, slits and multiple outer angles; six independent outer variables as previously discussed',
 shape_gradient_method='Six independently validated ALE shape and Br columns; exact no-ledge support geometry',
 validation_plan='CAD range and separate Br/velocity checks; one initial field, six residual columns (no FEM solves), one two-step combined Taylor test',
 initial_values_policy='Retain prior all-left inner directions and15deg outer initialization for comparable starts',
 outer_bounds_reason='Retain12..28deg,14mm central yoke and3mm base; top contact ends exactly at magnet bottom edge with tapered outer side',
 configuration_confirmation_pending=[],solve_authorized=True)
(DST/'config/experiment.json').write_text(json.dumps(spec,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
(DST/'config/model_spec.json').write_text(json.dumps(dict(ROI_center_z_mm=36.,ROI_full_dimensions_xyz_mm=[15.,15.,4.],inner_shift_z_mm=2.),indent=2)+'\n')
(DST/'change_request.json').write_text(json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_run=SRC.name,
 changes=['ROI center40->36mm','all16 inner cylinder centers +z2mm','outer6 independently variable, no left/right or depth sharing','upper1mm slits, bottom3mm continuous'],
 inherited=['14mm yoke','no microscopic outer ledge','all strengths1','inner5 symmetry groups','N40 and nonlinear steel','ROI15x15x4 volume','objective weight and all accuracy/physical constraints','30 iteration cap'],
 initial='inner5 all180deg, outer6 all15deg',new_optimization_requested=True),indent=2)+'\n')
print(DST)
