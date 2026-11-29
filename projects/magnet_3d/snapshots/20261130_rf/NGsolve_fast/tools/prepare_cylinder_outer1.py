import ast,datetime,hashlib,json,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'runs/opt_cylinder16_outer6_yoke14_roi40_deer_20261105_v1'
DST=ROOT/'runs/opt_cylinder16_outer1_noslit_yoke14_roi40_deer_20261105_v1'
assert (DST/'prepared.json').exists()
(DST/'source').mkdir(exist_ok=True)
for folder in ('code','config','inputs_2d'):
 if (DST/folder).exists():shutil.move(str(DST/folder),str(DST/'source'/('default_template_'+folder)))
 shutil.copytree(SRC/folder,DST/folder)
shutil.copy2(SRC/'linux_python.sh',DST/'linux_python.sh')
manifest=[]
for folder in ('code','config','inputs_2d'):
 for p in (SRC/folder).rglob('*'):
  if p.is_file():manifest.append(dict(path=p.relative_to(SRC).as_posix(),sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
(DST/'source/previous_run_manifest.json').write_text(json.dumps(dict(source_run=SRC.name,files=manifest),indent=2)+'\n')
spec=json.loads((DST/'config/experiment.json').read_text(encoding='utf8'))
spec.update(model='cylinder16_outer1_noslit_yoke14',variable_count=6,outer_angle_group_indices=[5],
 shape_gradient_method='Single combined ALE velocity and Br column for all six outer magnets',
 human_authorization='2026-11-05 user requested all outer magnets moving together, no slits, avoid microscopic yoke-edge steps, and limit repeated sensitivity verification',
 validation_plan='One actual initial GPU field, native CPU tangent consistency, one shared-angle residual difference and one two-step nonlinear Taylor direction; prior unchanged solver verification retained',
 outer_bounds_reason='Interior12..28deg, common fixed pivot; full20mm support ends exactly at magnet bottom edge; outer side tapers to continuous3mm base; no ledge',
 optimization_authorized=False,numerical_validation_pending=True,shape_gradient_validation_pending=True)
(DST/'config/experiment.json').write_text(json.dumps(spec,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
(DST/'change_request.json').write_text(json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),source_run=SRC.name,
 changes=['outer6 independent -> one common angle with mirrored rigid motion','remove slits','support top ends at magnet bottom edge, tapered side to3mm base; no microscopic ledge'],
 inherited=['yoke14mm downward addition','central topz0','ROI15x15x4 center40','inner5angle groups allleft','all22N40 strength1','outerinitial15 bounds12..28','materials/objective/tolerances/physicalconstraints'],
 computational_bounds_restrict_full_physical_range=True,new_optimization_requested=True),indent=2)+'\n')
print(DST)
