"""Postprocessing labels follow the new ROI36/slit/11-variable model."""
from pathlib import Path
import ast
R=Path(__file__).resolve().parents[1]/'runs/opt_cylinder16_shift2_outer6_slit_yoke14_roi36_deer_20261105_v1'
p=R/'code/plot_final.py';s=p.read_text(encoding='utf8')
s=s.replace('Continuous yoke, no slits','Independent supports + continuous base')
s=s.replace('Cylindrical inner magnets + one shared outer angle','Raised cylindrical magnets + six independent outer angles')
s=s.replace('ROI 15 x 15 x 4 mm at z = 40 mm','ROI 15 x 15 x 4 mm at z = 36 mm; inner magnets +2 mm')
s=s.replace('yoke:14 mm, continuous, no slits','yoke14 mm; upper1 mm slits, continuous3 mm base')
s=s.replace('One common outer angle; mirrored motion on both sides.','Six independent outer angles; inner directions retain symmetry.')
s=s.replace('Ellipse((0,40)','Ellipse((0,36)').replace('z = 40 mm','z = 36 mm').replace('xy=(7.5,40)','xy=(7.5,36)')
s=s.replace('p-[0,0,40]','p-[0,0,36]').replace('(30,42)','(30,40)').replace('axvspan(38,42','axvspan(34,38').replace('axvline(40','axvline(36')
s=s.replace('z = 30-42 mm','z = 30-40 mm').replace('center_axis_field_gradient_z30_42.png','center_axis_field_gradient.png')
p.write_text(s,encoding='utf8')
p=R/'code/geometry_renderer.py';s=p.read_text().replace('Z=40.',"Z=float(cfg['ROI']['center_xyz_mm'][2])");p.write_text(s,encoding='utf8')
(R/'README_CASE.txt').write_text('Cylinder16 shifted +z2 mm; ROI center36 mm, ellipsoid15x15x4 mm. All22 N40 magnets active at strength1.\nInner5 symmetry groups plus six independent outer angles, total11. Outer initial15deg and12..28deg bounds.\nYoke14mm, upper1mm air slits at y[-11,-10] and[10,11], continuous3mm base. Each support contacts exact magnet bottom endpoint; no ledge.\nInitial inner directions all-left, same initialization policy as previous run.\nCurrent physics: cylinder_design.py -> slit_design.py; base_cylinder_model.py only supplies immutable inner symmetry/material definitions.\nStages: validate_shifted_geometry.py -> run_pipeline.py (validate_shifted, certify, optimize, finalchecks, saved-field export).\nRendering: plot_final.py; report_case.py. Earlier inherited shared_design/outer6_design_full and old validation/report scripts are not entry points for this run.\nNo changes to earlier runs; no Git, cloud or Library operations.\n',encoding='utf8')
for p in (R/'code').glob('*.py'):ast.parse(p.read_text(encoding='utf8'))
print('Output labels configured; no physics changes')
