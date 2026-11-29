"""Create independent z36 drivers only; no fields or optimization are run here."""
from pathlib import Path
import ast
import shutil

P=Path(__file__).resolve().parents[1]
old=P/'shift3mm_depth_sweep_design'
new=P/'shift3mm_z36_depth_sweep_design'
assert not new.exists()
new.mkdir()
names=['design3d.py','roi_objective.py','run_study.py','validate_gradient.py','finalize.py',
 'render_geometry.py','report_run.py','complete_local.py','check_job_completion.py',
 'monitor.py','progress_compact.py','seal_best_after_failure.py','diagnose_saved_matrix.py',
 'execute_condition.py','compare_conditions.py','finish_sweep.py']
for name in names:
 s=(old/name).read_text()
 s=s.replace('shift3mm_depth_sweep_design','shift3mm_z36_depth_sweep_design')
 s=s.replace('_z40_20261031_v1','_z36_20261101_v1')
 s=s.replace('z40','z36').replace('z=40','z=36').replace('[0,0,40]','[0,0,36]').replace('(0,0,40)','(0,0,36)')
 if name=='validate_gradient.py':
  s=s.replace('for j in (0,6,16,26,27):','for j in (6,27):')
  s=s.replace('residual_variables_checked=5','residual_variables_checked=2')
  s=s.replace("scope='Fixed3x3 magnet +z2mm and depth sweep;5 residual checks covering low/mid/high shifted segments,unshifted and main;one mixed28 Taylor direction; unchanged diagnostic binary;fixed-topology ALE, not remesher differentiation'", "scope='ROI moved z40 to z36; inherited fixed magnet geometry; new volume observation and state derivatives;2 residual checks (small inner/main),one mixed28 Taylor direction;unchanged GPU assembly/diagnostics;fixed-topology ALE,not remesher differentiation'")
 if name=='complete_local.py':s=s.replace('assert maxz<38.5','assert maxz<34.5')
 if name=='render_geometry.py':
  s=s.replace("D=float(cfg['depth_mm']);L=(D-4)/5;HALF=D/2", "D=float(cfg['depth_mm']);L=(D-4)/5;HALF=D/2;Z=float(cfg['ROI']['center_xyz_mm'][2])")
  s=s.replace('[[-10,-7,37],[10,7,44]', '[[-10,-7,Z-3],[10,7,Z+4]')
 if name=='report_run.py':
  s=s.replace('ROI center40mm.', 'ROI center36mm.')
 if name=='execute_condition.py':
  s=s.replace("choices=['initial','baseline']", "choices=['initial','baseline','gradient','optimize','independent_and_plots','geometry_image']")
  s=s.replace("stages=stages[0 if a.from_stage=='initial' else 1:]", "stages=stages[[q[0] for q in stages].index(a.from_stage):]")
 if name in ('compare_conditions.py','finish_sweep.py'):
  s=s.replace("angles=spec['initial_x_rad'],", '')
  s=s.replace('same z36 ROI, initial angles and p4 accuracy','same z36 ROI and p4 accuracy; depth-specific z40 starting angles')
  s=s.replace('identical_initial_angles_and_ROI=True','identical_ROI=True,initial_angles_from_each_depth_z40=True')
  s=s.replace('Same initial28 angles and fixed lambda.','Depth-specific validated z40 starting28 angles; fixed lambda.')
 (new/name).write_text(s,encoding='utf8',newline='\n')
 ast.parse(s)
print(new)
