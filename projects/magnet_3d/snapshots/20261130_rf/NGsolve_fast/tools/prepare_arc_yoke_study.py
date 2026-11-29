from pathlib import Path
import json,shutil,datetime
ROOT=Path(__file__).resolve().parents[1]
R=ROOT/'runs/geometry_arc_yoke_depth70_20261106_v1'
A=R/'source/default_template';A.mkdir(parents=True,exist_ok=False)
for n in ('code','config','inputs_2d'):
 s=(R/n).resolve();d=(A/n).resolve();assert s.is_relative_to(R.resolve()) and d.is_relative_to(R.resolve());shutil.move(str(s),str(d))
(R/'code').mkdir();(R/'config').mkdir()
cfg=dict(purpose='Geometry and small local mesh investigation only',solve_authorized=False,optimization_authorized=False,
 unit='mm',outer_width=30.,outer_height=20.,depth=70.,yoke_thickness=10.,minimum_remaining_yoke=3.,
 pivot_right_global=[20.,0.,0.],alpha_convention='positive: outer bottom endpoint moves downward; right side clockwise in xz',
 baseline_ledge='Synthetic short horizontal ledge at fixed x=30; not an exact reproduction of historical failure mesh',
 baseline_taper='Exact contact endpoint joined by straight taper to fixed bottom outer x=30; represents recent no-ledge construction',
 arc='True OCC circular edge centered on pivot, radius30, lower face z=-10; upper contact face follows rotated magnet bottom',
 CPU_workers=1,NGSolve_threads=1,BLAS_threads=1,new_field_solves=0,
 created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
(R/'config/experiment.json').write_text(json.dumps(cfg,indent=2)+'\n',encoding='utf8')
print(str(R))
